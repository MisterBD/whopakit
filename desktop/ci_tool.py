"""Helpers for .github/workflows/desktop.yml, the same on macOS, Windows and Linux (plain Python, no shell tricks).

    python desktop/ci_tool.py smoke   TARGET          packaged app, headless: API, pages, vendored files (must pass)
    python desktop/ci_tool.py window  TARGET          packaged app in its real window (reported, not blocking)
    python desktop/ci_tool.py package TARGET ARCHIVE  zip (tar.gz on Linux) with FIRST-LAUNCH.txt next to the app
    python desktop/ci_tool.py report  TARGET ARCHIVE  build-TARGET.txt: versions, sizes, step results, log tails
    python desktop/ci_tool.py combine DIR             build.txt from the build-*.txt files in DIR

Step outcomes come from the environment (STEP_<NAME>=success|failure|skipped), logs from $CI_LOGS.
"""
import glob, json, os, platform, re, shutil, subprocess, sys, tarfile, time, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
LOGS = os.environ.get("CI_LOGS") or os.path.join(ROOT, "ci-logs")
OUT = os.path.join(ROOT, "ci-out")
STEPS = ("syslibs", "fetch", "payload", "install", "pyinstaller", "smoke", "window", "package", "upload")


def app_dir():
    """Folder that goes into the archive."""
    return os.path.join(DIST, "Whopakit.app") if sys.platform == "darwin" else os.path.join(DIST, "Whopakit")


def exe():
    if sys.platform == "darwin":
        return os.path.join(DIST, "Whopakit.app", "Contents", "MacOS", "Whopakit")
    return os.path.join(DIST, "Whopakit", "Whopakit.exe" if os.name == "nt" else "Whopakit")


def run_app(args, out_json, timeout, log_name):
    os.makedirs(LOGS, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    cmd = [exe()] + args + [out_json]
    if sys.platform.startswith("linux") and "--smoke-window" in args:
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 1440x900x24"] + cmd
    env = dict(os.environ)
    env.pop("PYTHONUTF8", None)  # the user's environment: the app must not depend on it
    t = time.time()
    with open(os.path.join(LOGS, log_name), "w", encoding="utf-8") as log:
        log.write("$ " + " ".join(cmd) + "\n")
        log.flush()
        try:
            rc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=timeout, env=env).returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
        log.write(f"\nexit code {rc} after {time.time() - t:.0f} s\n")
    print(f"{' '.join(args)}: exit code {rc} after {time.time() - t:.0f} s")
    return rc


def cmd_smoke(target):
    out = os.path.join(OUT, "smoke.json")
    rc = run_app(["--smoke"], out, 600, "smoke.log")
    try:
        res = json.load(open(out, encoding="utf-8"))
    except (OSError, ValueError):
        print("no smoke report")
        return 1
    for c in res.get("checks", []):
        print(("ok  " if c["ok"] else "FAIL") + f" {c['name']} {c.get('ms', '')} {c.get('error', '')}")
    return 0 if (rc == 0 and res.get("passed")) else 1


def cmd_window(target):
    out = os.path.join(OUT, "window.json")
    rc = run_app(["--smoke-window"], out, 300, "window.log")
    try:
        print(open(out, encoding="utf-8").read())
    except OSError:
        print("no window report")
    return 0 if rc == 0 else 1


def cmd_package(target, archive):
    dest = os.path.join(DIST, archive)
    notes = os.path.join(ROOT, "desktop", "FIRST-LAUNCH.md")
    stage = os.path.join(DIST, "pkg", "Whopakit")
    os.makedirs(stage, exist_ok=True)
    shutil.copyfile(notes, os.path.join(stage, "FIRST-LAUNCH.txt"))
    if sys.platform == "darwin":  # ditto keeps the bundle's symlinks, modes and signature
        shutil.move(app_dir(), os.path.join(stage, "Whopakit.app"))
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", stage, dest], check=True)
    elif archive.endswith(".tar.gz"):
        with tarfile.open(dest, "w:gz", compresslevel=6) as tf:
            tf.add(os.path.join(stage, "FIRST-LAUNCH.txt"), arcname="Whopakit/FIRST-LAUNCH.txt")
            tf.add(app_dir(), arcname="Whopakit")
    else:
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.write(os.path.join(stage, "FIRST-LAUNCH.txt"), "Whopakit/FIRST-LAUNCH.txt")
            base = app_dir()
            for d, _, names in os.walk(base):
                for n in names:
                    p = os.path.join(d, n)
                    zf.write(p, "Whopakit/" + os.path.relpath(p, base).replace(os.sep, "/"))
    print(f"{dest}: {os.path.getsize(dest) / 1e6:.0f} MB")
    return 0


def _size(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for d, _, names in os.walk(path):
        for n in names:
            p = os.path.join(d, n)
            if not os.path.islink(p):
                total += os.path.getsize(p)
    return total


def _tail(path, n):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return ["(no log)"]
    return lines[-n:]


def _versions():
    out = {}
    try:
        import importlib.metadata as md
        for pkg in ("relate-db", "fastapi", "uvicorn", "pywebview", "pyinstaller", "PyQt6", "PyQt6-WebEngine",
                    "pythonnet", "pyobjc-core"):
            try:
                out[pkg] = md.version(pkg)
            except md.PackageNotFoundError:
                pass
    except ImportError:
        pass
    return out


def _codesign():
    if sys.platform != "darwin":
        return None
    for p in (os.path.join(DIST, "pkg", "Whopakit", "Whopakit.app"), app_dir()):
        if os.path.exists(p):
            r = subprocess.run(["codesign", "--verify", "--deep", "--strict", p], capture_output=True, text=True)
            return "valid (ad-hoc)" if r.returncode == 0 else ("invalid: " + (r.stderr or r.stdout).strip()[:300])
    return "no app"


def cmd_report(target, archive):
    L = []
    w = L.append
    w(f"== {target}")
    w(f"runner: {os.environ.get('RUNNER_NAME', '?')} ({os.environ.get('ImageOS', '?')} {os.environ.get('ImageVersion', '')})"
      f", {platform.platform()}, {platform.machine()}")
    w(f"python {platform.python_version()}; " + ", ".join(f"{k} {v}" for k, v in _versions().items()))
    w(f"ref {os.environ.get('GITHUB_REF_NAME', '')} commit {os.environ.get('GITHUB_SHA', '')[:7]} "
      f"run {os.environ.get('GITHUB_RUN_ID', '')}, {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}")
    steps = {s: os.environ.get(f"STEP_{s.upper()}", "") for s in STEPS}
    w("steps: " + ", ".join(f"{s} {v or 'not run'}" for s, v in steps.items()))
    a = os.path.join(DIST, archive)
    app_path = os.path.join(DIST, "pkg", "Whopakit", "Whopakit.app") if sys.platform == "darwin" else app_dir()
    if not os.path.exists(app_path):
        app_path = app_dir()
    w(f"app folder: {_size(app_path) / 1e6:.0f} MB" if os.path.exists(app_path) else "app folder: none")
    w(f"archive {archive}: {os.path.getsize(a) / 1e6:.0f} MB" if os.path.exists(a) else f"archive {archive}: none")
    cs = _codesign()
    if cs:
        w(f"codesign: {cs}")
    try:
        bi = json.load(open(os.path.join(ROOT, "desktop", "build", "payload", "desktop-build.json"), encoding="utf-8"))
        lg = bi.get("logos", {})
        w(f"payload: {len(bi.get('vendored', []))} CDN files vendored ({len(bi.get('failed', []))} failed); logos "
          f"{lg.get('entries')} entries, {lg.get('local')} local, {lg.get('bundled')} copied from Wikimedia Commons, "
          f"{lg.get('failed')} failed")
        for x in bi.get("logos_failed", [])[:8]:
            w(f"  logo not copied: {x['key']} {x['error']}")
    except (OSError, ValueError):
        w("payload: no desktop-build.json")
    try:
        r = json.load(open(os.path.join(OUT, "smoke.json"), encoding="utf-8"))
        w(f"SMOKE (headless): {'PASSED' if r.get('passed') else 'FAILED'}, graph open in {r.get('startup_seconds')} s, "
          f"all checks {r.get('total_seconds')} s, store {os.path.basename(r.get('store', ''))}, "
          f"UTF-8 mode {r.get('utf8_mode')}")
        if r.get("error"):
            w(f"  error: {r['error']}")
        for c in r.get("checks", []):
            extra = f" {c['error']}" if c.get("error") else ""
            extra += f" missing {c['missing']}" if c.get("missing") else ""
            w(f"  {'ok  ' if c['ok'] else 'FAIL'} {c['name']}" + (f" ({c['ms']} ms)" if "ms" in c else "")
              + ("" if c.get("required", True) else " [informative]") + extra)
        w(f"  requests: {r.get('requests')}")
    except (OSError, ValueError):
        w("SMOKE (headless): no report")
    try:
        r = json.load(open(os.path.join(OUT, "window.json"), encoding="utf-8"))
        pr = r.get("probe", {})
        w(f"WINDOW: {r.get('window')} ({r.get('mode', '')}); title {pr.get('title')!r}, rendered {pr.get('rendered')}, "
          f"links {pr.get('links')}, cytoscape {pr.get('cytoscape')}, requests {r.get('requests')}")
        if r.get("error"):
            w(f"  error: {r['error']}")
        if pr.get("ua"):
            w(f"  engine: {pr['ua']}")
    except (OSError, ValueError):
        w("WINDOW: no report")
    pyi = os.path.join(LOGS, "pyinstaller.log")
    if os.path.exists(pyi):
        warn = [x for x in _tail(pyi, 100000) if "WARNING" in x]
        w(f"pyinstaller warnings: {len(warn)}")
        for x in [x for x in warn if "not found" in x.lower() or "hidden import" in x.lower()][:12]:
            w("  " + x.strip()[:220])
    for step, log, n in (("syslibs", "syslibs.log", 25), ("fetch", "fetch.log", 25), ("payload", "payload.log", 25),
                         ("install", "install.log", 40), ("pyinstaller", "pyinstaller.log", 60),
                         ("smoke", "smoke.log", 50), ("window", "window.log", 40), ("package", "package.log", 20),
                         ("upload", "upload.log", 20)):
        if steps.get(step) == "failure":
            w(f"--- last lines of {log}")
            L.extend("  " + x[:300] for x in _tail(os.path.join(LOGS, log), n))
    app_log = os.path.join(os.environ.get("WHOPAKIT_DATA_DIR", ""), "logs", "whopakit.log")
    if os.path.exists(app_log):
        w("--- app log (last lines)")
        L.extend("  " + x[:300] for x in _tail(app_log, 25))
    text = "\n".join(L) + "\n"
    dest = os.path.join(ROOT, f"build-{target}.txt")
    with open(dest, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)
    return 0


def cmd_combine(folder):
    parts = sorted(glob.glob(os.path.join(folder, "build-*.txt")))
    head = [f"Whopakit desktop build report, {os.environ.get('GITHUB_REF_NAME', '')} "
            f"(commit {os.environ.get('GITHUB_SHA', '')[:7]}, run {os.environ.get('GITHUB_RUN_ID', '')})", ""]
    for p in parts:
        first = open(p, encoding="utf-8", errors="replace").read().splitlines()
        smoke = next((x for x in first if x.startswith("SMOKE")), "SMOKE: no report")
        win = next((x for x in first if x.startswith("WINDOW")), "WINDOW: no report")
        arc = next((x for x in first if x.startswith("archive")), "archive: none")
        head.append(f"{os.path.basename(p)[6:-4]:12} {arc} | {smoke.split(',')[0]} | {win.split(';')[0]}")
    body = ["", ""] + [open(p, encoding="utf-8", errors="replace").read() for p in parts]
    sys.stdout.write("\n".join(head) + "\n".join(body))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # a Windows console cannot print every character of a log
        except (AttributeError, ValueError):
            pass
    cmd, rest = sys.argv[1], sys.argv[2:]
    sys.exit({"smoke": cmd_smoke, "window": cmd_window, "package": cmd_package, "report": cmd_report,
              "combine": cmd_combine}[cmd](*rest))
