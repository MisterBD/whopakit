"""Whopakit desktop: the whole web app and graph on your own computer, offline.

Starts the FastAPI app (app.py) on 127.0.0.1 with the bundled Relate graph opened read-only, then shows it in a
native window (pywebview: WebKit on macOS, WebView2 on Windows, Qt WebEngine on Linux). When no window can open, the
app opens in the default browser instead. Closing the window stops the server. One instance at a time.

From a checkout (store fetched with scripts/fetch_store.sh):
    pip install -r desktop/requirements-desktop.txt
    python desktop/whopakit_desktop.py [--browser | --serve] [--port N] [--store PATH]
Packaged: Whopakit.app, Whopakit.exe or ./Whopakit (desktop/whopakit.spec, built by .github/workflows/desktop.yml).
Logs and window data: the user's app data folder (see --where).

Checks used by the build (no lock, no browser, exit code 0 when everything passed):
    --smoke OUT.json          headless: start the server, call the main routes, stop.
    --smoke-window OUT.json   open the real window, wait for the page to render, read it back, close.
"""
import argparse, base64, collections, json, logging, logging.handlers, os, secrets, socket, subprocess, sys, threading
import time, urllib.request, webbrowser

APP_NAME = "Whopakit"
VERSION = "1.0.0"
FROZEN = bool(getattr(sys, "frozen", False))
ROOT = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFERRED_PORT = 47631        # a stable port keeps the same origin, so the window's local storage survives a restart
STARTUP_TIMEOUT = 120         # seconds to open the graph (about 4 s on a laptop)
BROWSER_IDLE_MINUTES = 120    # browser fallback only: stop after this long without a request
BG, INK, GREEN = "#F7F8F4", "#2F3A2F", "#3F5E45"  # palette v4: chalk white, text, sage green ink

log = logging.getLogger("whopakit")


# ---------------------------------------------------------------- places on disk
def data_dir():
    """Per-user folder for logs, the single-instance lock and the window's storage."""
    if os.environ.get("WHOPAKIT_DATA_DIR"):
        return os.environ["WHOPAKIT_DATA_DIR"]
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        return os.path.join(home, "Library", "Application Support", APP_NAME)
    if os.name == "nt":
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or home, APP_NAME)
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), APP_NAME.lower())


def default_store():
    for p in (os.environ.get("SP_STORE"), os.path.join(ROOT, "store", "sameplant.rl")):
        if p and os.path.exists(p):
            return p
    return os.path.join(ROOT, "store", "sameplant.rl")


def bundle_info():
    """desktop-build.json, written next to the bundled files by desktop/prepare_payload.py (absent in a checkout)."""
    try:
        with open(os.path.join(ROOT, "desktop-build.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def icon_path():
    for p in (os.path.join(ROOT, "static", "assets", "app-icon-512.png"),):
        if os.path.exists(p):
            return p
    return None


def setup_logging(folder, also_console):
    os.makedirs(os.path.join(folder, "logs"), exist_ok=True)
    path = os.path.join(folder, "logs", "whopakit.log")
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    fh = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    fh.addFilter(_quiet_shutdown)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(fh)
    no_console = sys.stderr is None or sys.stdout is None
    if no_console:  # windowed build on Windows: no console, print() must not fail
        stream = open(path, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or stream
        sys.stderr = sys.stderr or stream
    if also_console and not no_console:  # (with no console, stderr is the log file itself: no double lines)
        ch = logging.StreamHandler(sys.stderr)
        ch.setFormatter(fmt)
        ch.addFilter(_quiet_shutdown)
        root.addHandler(ch)
    return path


def _quiet_shutdown(record):
    """Closing the window drops the page's open connections: asyncio on Windows reports ConnectionResetError and
    uvicorn reports the cancelled requests (a video still streaming). Harmless at that point; keep them out of the log."""
    exc = record.exc_info[1] if record.exc_info else None
    if exc is not None and type(exc).__name__ in ("ConnectionResetError", "CancelledError"):
        return False
    msg = record.getMessage() if record.name == "asyncio" else ""
    return not ("ConnectionResetError" in msg or "WinError 10054" in msg)


# ---------------------------------------------------------------- one instance at a time
class InstanceLock:
    def __init__(self, folder):
        self.path = os.path.join(folder, "whopakit.lock")
        self.info = os.path.join(folder, "instance.json")
        self.fh = None

    def acquire(self):
        fh = open(self.path, "a+")
        try:
            if os.name == "nt":
                import msvcrt
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        self.fh = fh
        return True

    def publish(self, **info):
        with open(self.info, "w", encoding="utf-8") as f:
            json.dump(info, f)

    def running(self):
        try:
            with open(self.info, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def release(self):
        if self.fh:
            try:
                os.remove(self.info)
            except OSError:
                pass
            self.fh.close()
            self.fh = None


def wake_running_instance(info):
    """A second launch brings the first window to the front (or reopens the browser tab in browser mode)."""
    url = info.get("url")
    if not url:
        return False
    if info.get("mode") != "browser":
        try:
            with urllib.request.urlopen(f"{url}api/desktop/focus?token={info.get('token', '')}", timeout=3) as r:
                if r.status == 200:
                    return True
        except OSError:
            pass
    return webbrowser.open(url)


# ---------------------------------------------------------------- the web app, read-only, on localhost
def _agent_stub():
    """The live agent needs the internet, an AI provider key and the Relate CLI: the desktop app answers 'not
    available', and the agent page then plays its recorded runs (static/agent/agent.js falls back by itself)."""
    import types
    from fastapi import APIRouter
    from fastapi.responses import JSONResponse
    router = APIRouter()
    note = ("The live agent needs an internet connection and an AI provider key, so the desktop app plays recorded "
            "runs. Live questions: https://whopakit.org")

    @router.get("/api/agent/status")
    def status():
        return {"available": False, "provider": "desktop", "busy": False, "note": note}

    @router.post("/api/agent/ask")
    def ask():
        return JSONResponse({"detail": note}, status_code=503)

    @router.get("/api/agent/run/{rid}")
    def run(rid: str):
        return JSONResponse({"detail": "Unknown run."}, status_code=404)

    @router.get("/api/agent/memory")
    def memory(limit: int = 8):
        return {"runs": [], "total": 0, "source": "desktop"}

    mod = types.ModuleType("agent_api")
    mod.router = router
    return mod


def load_app(store, server):
    """Import app.py with the store opened read-only (the bundle can sit in a read-only folder) and add the
    desktop routes: health, focus, and a request counter used by the checks."""
    os.environ["SP_STORE"] = store
    os.environ.setdefault("RELATE_TELEMETRY", "0")
    import mimetypes  # the Windows registry can map .js to text/plain: modules, fonts and WASM must keep their type
    for ext, typ in ((".js", "text/javascript"), (".mjs", "text/javascript"), (".css", "text/css"),
                     (".json", "application/json"), (".wasm", "application/wasm"), (".svg", "image/svg+xml"),
                     (".woff2", "font/woff2"), (".webp", "image/webp"), (".webmanifest", "application/manifest+json")):
        mimetypes.add_type(typ, ext)
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import relate
    _connect = relate.connect

    def connect_read_only(database=":memory:", *a, **kw):
        kw["read_only"] = True
        return _connect(database, *a, **kw)

    relate.connect = connect_read_only           # app.py calls relate.connect(STORE): same call, read-only
    sys.modules.setdefault("agent_api", _agent_stub())
    t = time.time()
    import app as webapp
    log.info("graph opened in %.1f s: %s (relate-db %s)", time.time() - t, store, getattr(relate, "__version__", "?"))
    api = webapp.app

    @api.middleware("http")
    async def count_requests(request, call_next):
        resp = await call_next(request)
        p = request.url.path
        kind = ("vendor" if p.startswith("/static/_vendor/") else "api" if p.startswith("/api/")
                else "static" if p.startswith("/static/") else "page")
        server.requests[f"{kind} {resp.status_code}"] += 1
        server.last_request = time.time()
        if (resp.status_code == 404 and request.method == "GET" and kind in ("page", "static")
                and "text/html" in request.headers.get("accept", "")):
            # a page that is not in the offline bundle (the map lives on the website): a way back, not raw JSON
            from fastapi.responses import HTMLResponse
            import html as _html
            online = _html.escape("https://whopakit.org" + p, quote=True)
            return HTMLResponse(splash_html(
                "Not in the offline app",
                f'This page needs the website. Online: <a href="{online}" target="_blank" rel="noopener">{online}</a>'
                f'<br><a href="/">Back to Whopakit</a>', error=True), status_code=404)
        return resp

    def health():
        info = bundle_info()
        return {"ok": True, "app": "whopakit-desktop", "version": VERSION, "relate_db": getattr(relate, "__version__", "?"),
                "store": os.path.basename(store), "store_mb": round(os.path.getsize(store) / 1e6, 1),
                "read_only": True, "frozen": FROZEN, "platform": sys.platform, "python": sys.version.split()[0],
                "vendored_assets": len(info.get("vendored", [])), "build": info.get("build", {})}

    def focus(token: str = ""):
        if token != server.token:
            return {"ok": False}
        if server.on_focus:
            server.on_focus()
        return {"ok": True}

    api.add_api_route("/api/desktop/health", health, methods=["GET"])
    api.add_api_route("/api/desktop/focus", focus, methods=["GET"])
    if not any(getattr(r, "path", None) == "/api/health" for r in api.routes):
        api.add_api_route("/api/health", health, methods=["GET"])
    server.webapp = webapp
    return api


def bind_port(preferred):
    """Bind 127.0.0.1 only. Try the stable port first, then a few next ones, then any free port."""
    for port in ([preferred] + [preferred + i for i in range(1, 6)] if preferred else []) + [0]:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            s.listen(128)
            s.set_inheritable(True)
            return s
        except OSError:
            s.close()
    raise OSError("no free port on 127.0.0.1")


class Server:
    def __init__(self, store, port):
        self.store, self.port_pref = store, port
        self.ready = threading.Event()
        self.failed = None
        self.uv = None
        self.webapp = None
        self.on_focus = None
        self.token = secrets.token_urlsafe(16)
        self.requests = collections.Counter()
        self.last_request = time.time()
        self.sock = bind_port(port)
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}/"

    def start(self):
        threading.Thread(target=self._run, name="whopakit-server", daemon=True).start()
        return self

    def _run(self):
        try:
            import uvicorn
            api = load_app(self.store, self)
            self.uv = uvicorn.Server(uvicorn.Config(api, log_config=None, access_log=False, lifespan="off",
                                                    timeout_graceful_shutdown=3))
            threading.Thread(target=self._watch, daemon=True).start()
            self.uv.run(sockets=[self.sock])
        except BaseException as e:  # noqa: BLE001 (shown in the window and the log)
            log.exception("server failed")
            self.failed = f"{type(e).__name__}: {e}"
            self.ready.set()

    def _watch(self):
        while not self.ready.is_set():
            if self.uv is not None and self.uv.started:
                log.info("serving %s", self.url)
                self.ready.set()
                return
            time.sleep(0.05)

    def wait(self, timeout=STARTUP_TIMEOUT):
        return self.ready.wait(timeout) and not self.failed

    def stop(self):
        if self.uv is not None:
            self.uv.should_exit = True
        w = self.webapp
        if w is not None:  # close the graph in the thread that opened it (relate-db 1.6.0 panics at exit otherwise)
            try:
                w._exec.submit(w._db.close).result(timeout=5)
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------- window
def _icon_data_uri():
    p = os.path.join(ROOT, "static", "assets", "app-icon-192.png")
    try:
        with open(p, "rb") as f:
            return "data:image/png;base64," + base64.b64encode(f.read()).decode()
    except OSError:
        return ""


def splash_html(title, text, error=False):
    img = _icon_data_uri()
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>{APP_NAME}</title><style>
html,body{{height:100%;margin:0;background:{BG};color:{INK};font:16px/1.5 system-ui,-apple-system,'Segoe UI',sans-serif}}
main{{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;text-align:center;padding:0 24px}}
img{{width:112px;height:112px}} a{{color:{GREEN}}} h1{{font-size:26px;margin:0;color:{GREEN}}} p{{margin:0;max-width:560px;color:#5F6B5F}}
.dot{{display:inline-block;width:9px;height:9px;border-radius:50%;background:{'#C9654C' if error else '#8FB08F'};margin-right:8px;
animation:{'none' if error else 'pulse 1.1s ease-in-out infinite'}}}
@keyframes pulse{{50%{{opacity:.25}}}} code{{font:13px ui-monospace,Menlo,monospace;background:#EEF2EA;padding:2px 6px;border-radius:6px;word-break:break-all}}
</style></head><body><main>{'<img alt="" src="' + img + '">' if img else ''}<h1>{title}</h1><p><span class="dot"></span>{text}</p></main></body></html>"""


def wait_http(url, timeout):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(url + "api/desktop/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(0.3)
    return False


WINDOW_PROBE = """JSON.stringify({title: document.title, href: location.href, ready: document.readyState,
  rendered: !!document.querySelector('#view') && !document.querySelector('#view .loading'),
  links: document.querySelectorAll('a').length, text: (document.body ? document.body.innerText.length : 0),
  cytoscape: typeof window.cytoscape, ua: navigator.userAgent})"""


def run_window(url, wait_ready, log_path, check_out=None, focus_hook=None, stdin_focus=False):
    """Native window (main thread). Returns 0 when the user closed it, raises when no window can be created.
    wait_ready() -> (ok, message) blocks until the server answers."""
    if sys.platform.startswith("linux"):  # the bundle ships Qt WebEngine (GTK's WebKit cannot be bundled)
        os.environ.setdefault("PYWEBVIEW_GUI", os.environ.get("WHOPAKIT_GUI", "qt"))
    import webview
    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    if sys.platform == "win32":  # without the WebView2 runtime pywebview would fall back to Internet Explorer
        from webview.platforms import winforms
        if getattr(winforms, "renderer", "") != "edgechromium":
            raise RuntimeError(f"WebView2 runtime not found (renderer {getattr(winforms, 'renderer', '?')})")
    w, h = 1280, 860
    try:
        s = webview.screens[0]
        w, h = min(w, int(s.width * 0.92)), min(h, int(s.height * 0.9))
    except Exception:  # noqa: BLE001
        pass
    win = webview.create_window(APP_NAME, html=splash_html(APP_NAME, "Opening the graph on this computer..."),
                                width=w, height=h, min_size=(860, 600), background_color=BG, text_select=True,
                                zoomable=True)
    result = {"window": "opened"}

    def write_check():  # before closing the window: a toolkit may end the process when its last window closes
        if check_out:
            with open(check_out, "w", encoding="utf-8") as f:
                json.dump(result, f, indent=1)

    def bring_front():
        try:
            win.restore()
            win.show()
            win.on_top = True
            win.on_top = False
        except Exception:  # noqa: BLE001
            log.exception("focus")

    if focus_hook is not None:
        focus_hook(bring_front)
    if stdin_focus:
        def read_stdin():
            for line in sys.stdin:
                if line.strip() == "focus":
                    bring_front()
        threading.Thread(target=read_stdin, daemon=True).start()

    def after_start():
        ok, msg = wait_ready()
        if not ok:
            win.load_html(splash_html("Whopakit could not start", f"{msg}<br>Details: <code>{log_path}</code>", True))
            result.update(window="error", error=msg)
            if check_out:
                write_check()
                time.sleep(1)
                win.destroy()
            return
        win.load_url(url)
        if check_out:
            probe = {}
            end = time.time() + 90
            while time.time() < end:
                time.sleep(1)
                try:
                    probe = json.loads(win.evaluate_js(WINDOW_PROBE) or "{}")
                except Exception as e:  # noqa: BLE001
                    probe = {"error": str(e)}
                if probe.get("ready") == "complete" and probe.get("rendered") and probe.get("href", "").startswith(url):
                    time.sleep(3)  # let fonts and pictures settle, they are counted by the server
                    break
            result.update(window="ok" if probe.get("rendered") else "page did not render", probe=probe)
            write_check()
            win.destroy()

    kw = {"private_mode": False, "storage_path": os.path.join(data_dir(), "webview")}
    if sys.platform.startswith("linux"):
        kw["gui"] = os.environ["PYWEBVIEW_GUI"]
        if icon_path():
            kw["icon"] = icon_path()
    webview.start(after_start, **kw)
    return 0 if (not check_out or result.get("window") == "ok") else 3


# ---------------------------------------------------------------- the three ways to show the app
def browser_mode(srv, idle_minutes, open_browser=True):
    """Serve until Ctrl+C, SIGTERM or (browser fallback only) a long idle time. --serve: no browser, no idle stop."""
    log.info("%s mode: %s", "browser" if open_browser else "serve", srv.url)
    if not srv.wait():
        log.error("server did not start: %s", srv.failed)
        print(f"Whopakit could not start: {srv.failed}", flush=True)
        return 1
    if open_browser:
        webbrowser.open(srv.url)
    stop = threading.Event()
    try:
        import signal
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
    except (ValueError, OSError):
        pass
    print(f"Whopakit is running at {srv.url} (stop with Ctrl+C" +
          (f"; it also stops after {idle_minutes} minutes without use)." if idle_minutes else ")."), flush=True)
    try:
        while not stop.wait(5):
            if idle_minutes and time.time() - srv.last_request > idle_minutes * 60:
                log.info("idle for %d minutes, stopping", idle_minutes)
                break
    except KeyboardInterrupt:
        pass
    return 0


def window_in_process(srv, log_path, check_out=None):
    def ready():
        return (True, "") if srv.wait() else (False, srv.failed or "the graph took too long to open")
    return run_window(srv.url, ready, log_path, check_out=check_out,
                      focus_hook=lambda f: setattr(srv, "on_focus", f))


def window_child(srv, args, log_path, check_out=None):
    """Linux: the Qt window runs in a child process, so a missing system library cannot take the server down;
    the parent falls back to the browser when the child dies at once."""
    cmd = [sys.executable] + ([] if FROZEN else [os.path.abspath(__file__)]) + ["--window-only", srv.url]
    if check_out:
        cmd += ["--check-out", check_out]
    t = time.time()
    child = subprocess.Popen(cmd, stdin=subprocess.PIPE, text=True)

    def focus():
        try:
            child.stdin.write("focus\n")
            child.stdin.flush()
        except OSError:
            pass

    srv.on_focus = focus
    stopping = []

    def on_term(*_):  # stopping the app (logout, kill) closes the window too
        stopping.append(1)
        child.terminate()

    try:
        import signal
        signal.signal(signal.SIGTERM, on_term)
    except (ValueError, OSError):
        pass
    rc = child.wait()
    log.info("window process ended with code %s after %.0f s", rc, time.time() - t)
    if stopping:
        return 0
    if rc != 0 and time.time() - t < 12 and not check_out:
        return None  # the window could not open (Qt stops within a second or two): the caller opens the browser
    return rc


# ---------------------------------------------------------------- headless check
def smoke(srv, out):
    t0 = time.time()
    res = {"version": VERSION, "frozen": FROZEN, "platform": sys.platform, "python": sys.version.split()[0],
           "utf8_mode": sys.flags.utf8_mode, "store": srv.store, "checks": []}
    ok_start = srv.wait()
    res["startup_seconds"] = round(time.time() - t0, 1)
    if not ok_start:
        res["error"] = srv.failed or "timeout"
        res["passed"] = False
        return res

    def get(path, body=None):
        req = urllib.request.Request(srv.url + path.lstrip("/"), data=json.dumps(body).encode() if body else None,
                                     headers={"Content-Type": "application/json"} if body else {})
        t = time.time()
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, raw, round((time.time() - t) * 1000)

    def check(name, path, test, body=None, required=True):
        entry = {"name": name, "path": path, "required": required}
        try:
            st, raw, ms = get(path, body)
            entry.update(status=st, ms=ms, bytes=len(raw))
            entry["ok"] = bool(st == 200 and test(raw))
        except Exception as e:  # noqa: BLE001
            entry.update(ok=False, error=f"{type(e).__name__}: {e}"[:300])
        res["checks"].append(entry)
        return entry

    J = lambda raw: json.loads(raw)  # noqa: E731
    D = lambda raw: J(raw).get("data", {})  # noqa: E731
    check("health", "/api/desktop/health", lambda r: J(r).get("ok") is True and J(r).get("read_only") is True)
    check("home page", "/", lambda r: b"Whopakit" in r)
    check("graph counts", "/api/stats", lambda r: D(r)["counts"]["Plant"] > 1000 and D(r)["counts"]["Recall"] > 100)
    check("demo recall 17265 (Morbier)", "/api/recall/17265", lambda r: D(r)["recall"]["id"] == "17265")
    plant = check("demo plant FR-25-155-001", "/api/plant/FR-25-155-001", lambda r: D(r)["plant"]["products"] > 10)
    code = None
    try:
        _, raw, _ = get("/api/plant/FR-25-155-001")
        code = next((p.get("code") for p in D(raw).get("products", []) if p.get("code")), None)
    except Exception:  # noqa: BLE001
        pass
    if plant.get("ok") and code:
        check("product from the graph", f"/api/product/{code}", lambda r: D(r)["in_graph"] is True)
    check("search", "/api/search?q=morbier", lambda r: len(D(r).get("brands", [])) > 0)
    check("MCP tools over HTTP", "/tools/mcp", lambda r: len(J(r)["result"]["tools"]) > 3,
          body={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    check("agent page says offline", "/api/agent/status", lambda r: J(r).get("available") is False)
    check("app script", "/static/sp.js", lambda r: len(r) > 10000)
    check("galaxy page", "/static/galaxy/index.html", lambda r: b"sigma" in r)
    info = bundle_info()

    def not_served(files):
        bad = []
        for v in files:
            try:
                st, raw, _ = get(v["local"])
                if st != 200 or len(raw) != v["bytes"]:
                    bad.append(v["local"])
            except Exception:  # noqa: BLE001
                bad.append(v["local"])
        return bad

    vend = info.get("vendored", [])
    bad = not_served(vend)
    res["checks"].append({"name": f"vendored assets served locally ({len(vend)})", "ok": not bad and bool(vend) or not FROZEN,
                          "required": FROZEN, "missing": bad[:10]})
    if "logos" in info:  # brand logos: every entry local except the downloads that failed at build time
        lg, copied = info["logos"], info.get("logos_bundled", [])
        bad = not_served(copied)
        try:
            _, raw, _ = get("/static/assets/logos/logos.json")
            entries = json.loads(raw).get("logos", {}).values()
            left = sum(1 for e in entries if any(str(e.get(k) or "").startswith(("http:", "https:")) for k in ("url", "src")))
        except Exception:  # noqa: BLE001
            left = -1
        res["checks"].append({"name": f"brand logos in the app ({lg['entries'] - left if left >= 0 else '?'} of "
                                      f"{lg['entries']}, {len(copied)} copied from Wikimedia Commons)",
                              "ok": not bad and left == lg.get("failed", 0), "required": FROZEN, "missing": bad[:10],
                              "remote_left": left})
    # a barcode outside the graph: Open Food Facts live lookup, a missing network must not break the answer
    check("barcode outside the graph (live lookup or graceful miss)", "/api/product/3017620422003",
          lambda r: "product" in D(r), required=False)
    res["passed"] = all(c["ok"] for c in res["checks"] if c.get("required", True))
    res["total_seconds"] = round(time.time() - t0, 1)
    return res


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(prog=APP_NAME, description="Whopakit, offline, in a desktop window.")
    ap.add_argument("--browser", action="store_true", help="open in the default browser instead of a window")
    ap.add_argument("--serve", action="store_true", help="only serve on localhost (for a browser or an MCP client)")
    ap.add_argument("--port", type=int, default=PREFERRED_PORT, help="localhost port to try first")
    ap.add_argument("--store", default=None, help="Relate store to open (default: the bundled graph)")
    ap.add_argument("--smoke", metavar="OUT", help="headless check, writes OUT (JSON)")
    ap.add_argument("--smoke-window", metavar="OUT", help="window check, writes OUT (JSON)")
    ap.add_argument("--where", action="store_true", help="print the data and log folder, then exit")
    ap.add_argument("--version", action="version", version=f"{APP_NAME} desktop {VERSION}")
    ap.add_argument("--window-only", metavar="URL", help=argparse.SUPPRESS)   # Linux child process
    ap.add_argument("--check-out", metavar="OUT", help=argparse.SUPPRESS)
    args, _unknown = ap.parse_known_args(argv)  # macOS may add -psn_... on old systems

    folder = data_dir()
    if args.where:
        print(folder)
        return 0
    checking = bool(args.smoke or args.smoke_window)
    log_path = setup_logging(folder, also_console=checking or not FROZEN)

    if args.window_only:  # child process: only the window, the parent serves
        log.info("window process for %s", args.window_only)
        return run_window(args.window_only, lambda: (wait_http(args.window_only, STARTUP_TIMEOUT), "no answer from the server"),
                          log_path, check_out=args.check_out, stdin_focus=True)

    log.info("%s desktop %s starting (%s, Python %s, frozen=%s)", APP_NAME, VERSION, sys.platform,
             sys.version.split()[0], FROZEN)
    lock = None
    if not checking:
        lock = InstanceLock(folder)
        if not lock.acquire():
            log.info("already running: waking the first instance")
            wake_running_instance(lock.running())
            return 0

    store = os.path.abspath(args.store or default_store())
    if not os.path.exists(store):
        log.error("store not found: %s", store)
        if checking:
            print(json.dumps({"passed": False, "error": f"store not found: {store}"}))
            return 1
    srv = Server(store, 0 if checking else args.port).start()
    mode = "serve" if args.serve else "browser" if args.browser else "window"
    code = 0
    try:
        if args.smoke:
            res = smoke(srv, args.smoke)
            res["requests"] = dict(srv.requests)
            with open(args.smoke, "w", encoding="utf-8") as f:
                json.dump(res, f, indent=1)
            print(json.dumps({k: res[k] for k in ("passed", "startup_seconds") if k in res}))
            return 0 if res["passed"] else 1
        if lock:
            lock.publish(url=srv.url, token=srv.token, mode=mode, pid=os.getpid(), version=VERSION)
        if mode == "window":
            try:
                if sys.platform.startswith("linux"):
                    code = window_child(srv, args, log_path, check_out=args.smoke_window)
                    if code is None:
                        raise RuntimeError("the window process stopped at once")
                else:
                    code = window_in_process(srv, log_path, check_out=args.smoke_window)
            except Exception as e:  # noqa: BLE001
                log.warning("no native window (%s): falling back to the browser", e)
                if args.smoke_window:
                    with open(args.smoke_window, "w", encoding="utf-8") as f:
                        json.dump({"window": "failed", "error": f"{type(e).__name__}: {e}"}, f)
                    return 2
                mode = "browser"
                if lock:
                    lock.publish(url=srv.url, token=srv.token, mode=mode, pid=os.getpid(), version=VERSION)
        if mode == "browser":
            code = browser_mode(srv, BROWSER_IDLE_MINUTES)
        elif mode == "serve":
            code = browser_mode(srv, None, open_browser=False)
        if args.smoke_window:
            try:
                with open(args.smoke_window, encoding="utf-8") as f:
                    res = json.load(f)
            except (OSError, ValueError):
                res = {"window": "no report"}
            res["requests"] = dict(srv.requests)
            res["mode"] = "child window" if sys.platform.startswith("linux") else "window"
            with open(args.smoke_window, "w", encoding="utf-8") as f:
                json.dump(res, f, indent=1)
        return code or 0
    finally:
        srv.stop()
        if lock:
            lock.release()
        log.info("stopped")


if __name__ == "__main__":
    rc = main()
    logging.shutdown()
    if FROZEN:  # skip interpreter teardown (GUI toolkits and the relate thread can hang or complain there)
        os._exit(rc or 0)
    sys.exit(rc or 0)
