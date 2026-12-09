"""Gather what the desktop app bundles, so that it works with no network at all.

    python desktop/prepare_payload.py --store store/sameplant.rl --out desktop/build/payload [--meta store/build-meta.json]
                                      [--logo-cache DIR] [--strict]

Writes OUT/static (a copy of static/ where every CDN script and Google Fonts stylesheet is downloaded once into
static/_vendor/ and the pages point there, and where every brand logo that the website shows live from Wikimedia
Commons is copied into static/assets/logos/files/commons/, its logos.json entry pointing there and keeping its licence,
page and original addresses), OUT/data/*.json (the side files app.py reads; not the raw extracts),
OUT/store/sameplant.rl (+ build-meta.json), OUT/agent_schema.json and OUT/desktop-build.json (what was vendored, sizes,
checksums), read by the packaged app's health route and by the build report.

A file that cannot be downloaded keeps its remote address (that page then needs the network for it) and is listed
under "failed" (CDN) or "logos_failed"; --strict turns a CDN failure, or more than 10 % of the logos failing, into an
error. Product photos are not copied (they stay remote and show a placeholder offline).
"""
import argparse, hashlib, html, json, os, re, shutil, sys, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = ".whopakit-payload"
TEXT = (".html", ".js", ".mjs", ".css")
CDN_RE = re.compile(r"https://(?:cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com|unpkg\.com)/[^\s\"'`()<>\\]+")
FONTS_RE = re.compile(r"https://fonts\.googleapis\.com/css2?\?[^\s\"'`()<>\\]+")
GSTATIC_RE = re.compile(r"url\((https://fonts\.gstatic\.com/[^)\s]+)\)")
SKIP = ("__pycache__", "*.pyc", ".DS_Store", "shots", "logo-proposals")
# a recent desktop browser: Google Fonts then answers with woff2 files and unicode-range subsets
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
# Wikimedia asks automated clients for a descriptive user agent with a way to reach the project
LOGO_UA = "WhopakitDesktopBuild/1.1 (https://github.com/MisterBD/whopakit; copies brand logos for the offline app)"
REMOTE_RE = re.compile(r"^https?://", re.I)
IMAGE_EXT = {"image/png": ".png", "image/svg+xml": ".svg", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}
DESKTOP_NOTE = (" Desktop app: the logos shown live from Wikimedia Commons on the website are copied into the app at build "
                "time (files/commons/), each entry keeping its licence, its Commons page and its original addresses "
                "(remote_url, remote_src).")


def fetch(url, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1 + 2 * i)
    raise last


def fetch_image(url, tries=4):
    """One logo from Wikimedia: follows redirects, waits and retries on 429 and 5xx, checks it is an image."""
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": LOGO_UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data, ctype, final = r.read(), (r.headers.get("Content-Type") or "").split(";")[0].strip().lower(), r.geturl()
            if not ctype.startswith("image/") or len(data) < 64:
                raise ValueError(f"not an image ({ctype or 'no type'}, {len(data)} bytes)")
            return data, ctype, final
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                raise
            try:
                wait = min(30.0, float(e.headers.get("Retry-After") or 0))
            except ValueError:
                wait = 0.0
            time.sleep(max(wait, 2.0 * (i + 1)))
        except (urllib.error.URLError, OSError) as e:
            last = e
            time.sleep(2.0 * (i + 1))
    raise last


def bundle_logos(static, report, cache=None):
    """Copy the logos that logos.json points at on Wikimedia (url, src) into files/commons/ and repoint the entries.
    Local logos (files/...) are already in the copy of static/. --logo-cache keeps downloads between runs."""
    path = os.path.join(static, "assets", "logos", "logos.json")
    info = {"entries": 0, "local": 0, "bundled": 0, "failed": 0}
    report["logos"], report["logos_bundled"], report["logos_failed"] = info, [], []
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    logos = d.get("logos", {})
    info["entries"] = len(logos)
    out_dir = os.path.join(static, "assets", "logos", "files", "commons")
    credits = []
    for key in sorted(logos):
        e = logos[key]
        remote = [u for u in (e.get("src"), e.get("url")) if u and REMOTE_RE.match(u)]
        if not remote:
            info["local"] += 1
            continue
        got, err = None, ""
        for u in remote:  # src first: the 250 px Commons thumbnail (sharp on HiDPI screens); then url (128 px)
            cached = os.path.join(cache, hashlib.sha1(u.encode()).hexdigest()) if cache else None
            try:
                if cached and os.path.exists(cached + ".json"):
                    with open(cached + ".json", encoding="utf-8") as f:
                        meta = json.load(f)
                    with open(cached, "rb") as f:
                        got = (f.read(), meta["type"], u)
                else:
                    data, ctype, _final = fetch_image(u)
                    got = (data, ctype, u)
                    time.sleep(0.15)  # gentle on Wikimedia
                    if cached:
                        os.makedirs(cache, exist_ok=True)
                        with open(cached, "wb") as f:
                            f.write(data)
                        with open(cached + ".json", "w", encoding="utf-8") as f:
                            json.dump({"url": u, "type": ctype}, f)
                break
            except Exception as ex:  # noqa: BLE001
                err = f"{type(ex).__name__}: {ex}"[:200]
        if not got:
            report["logos_failed"].append({"key": key, "url": remote[0], "error": err})
            continue
        data, ctype, used = got
        ext = IMAGE_EXT.get(ctype) or os.path.splitext(urllib.parse.urlsplit(used).path)[1].lower() or ".png"
        name = re.sub(r"[^a-z0-9._-]+", "-", key.lower()).strip("-") + ext
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, name), "wb") as f:
            f.write(data)
        rel = "files/commons/" + name
        e["remote_url"], e["remote_src"] = e.get("url"), e.get("src")
        e["url"] = e["src"] = rel
        info["bundled"] += 1
        report["logos_bundled"].append({"key": key, "local": "/static/assets/logos/" + rel, "bytes": len(data), "url": used})
        credits.append(f"{rel}\t{e.get('name', key)}\t{e.get('license', '')}\t{e.get('page', '')}")
    info["failed"] = len(report["logos_failed"])
    if info["bundled"]:
        d["source"] = (d.get("source") or "").rstrip() + DESKTOP_NOTE
        with open(os.path.join(out_dir, "CREDITS.tsv"), "w", encoding="utf-8") as f:
            f.write("file\tbrand\tlicence\tCommons page\n" + "\n".join(credits) + "\n")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fresh_dir(out):
    """OUT is rebuilt from scratch, but only a folder this script made (it holds the marker file) is ever removed."""
    if os.path.exists(out):
        if not os.path.exists(os.path.join(out, MARKER)):
            sys.exit(f"{out} exists and was not made by this script: choose an empty or new folder")
        shutil.rmtree(out)
    os.makedirs(out)
    open(os.path.join(out, MARKER), "w").close()


def vendor_static(static, report):
    """Download every CDN file and Google Fonts stylesheet referenced by the copied pages, rewrite the references."""
    vdir = os.path.join(static, "_vendor")
    files = []
    for d, _, names in os.walk(static):
        if os.path.abspath(d).startswith(os.path.abspath(vdir)):
            continue
        files += [os.path.join(d, n) for n in names if n.endswith(TEXT)]
    found = {}
    for f in files:
        with open(f, encoding="utf-8", errors="surrogateescape") as fh:
            txt = fh.read()
        for m in CDN_RE.finditer(txt):
            found.setdefault(m.group(0), "cdn")
        for m in FONTS_RE.finditer(txt):
            found.setdefault(m.group(0), "fonts")
    local = {}
    for url, kind in sorted(found.items()):
        real = html.unescape(url)
        try:
            if kind == "cdn":
                u = urllib.parse.urlsplit(real)
                rel = f"{u.netloc}{u.path}"
                data = fetch(real)
            else:
                css = fetch(real).decode("utf-8")
                for fm in sorted(set(GSTATIC_RE.findall(css))):
                    fu = urllib.parse.urlsplit(fm)
                    frel = "fonts/files/" + hashlib.sha1(fm.encode()).hexdigest()[:12] + os.path.splitext(fu.path)[1]
                    fdata = fetch(fm)
                    _write(vdir, frel, fdata)
                    report["vendored"].append({"url": fm, "local": "/static/_vendor/" + frel, "bytes": len(fdata)})
                    css = css.replace(fm, "/static/_vendor/" + frel)
                rel = "fonts/" + hashlib.sha1(real.encode()).hexdigest()[:12] + ".css"
                data = css.encode("utf-8")
            _write(vdir, rel, data)
            local[url] = "/static/_vendor/" + rel
            report["vendored"].append({"url": real, "local": local[url], "bytes": len(data)})
        except Exception as e:  # noqa: BLE001
            report["failed"].append({"url": real, "error": f"{type(e).__name__}: {e}"[:200]})
    changed = 0
    for f in files:
        with open(f, encoding="utf-8", errors="surrogateescape") as fh:
            txt = fh.read()
        new = txt
        for url in sorted(local, key=len, reverse=True):
            new = new.replace(url, local[url])
        if new != txt:
            with open(f, "w", encoding="utf-8", errors="surrogateescape") as fh:
                fh.write(new)
            changed += 1
    report["pages_rewritten"] = changed


def _write(vdir, rel, data):
    path = os.path.join(vdir, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--store", required=True)
    ap.add_argument("--meta", default=None, help="build-meta.json of the store (default: next to it)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--strict", action="store_true",
                    help="fail when a CDN file cannot be downloaded or more than 10 %% of the remote logos fail")
    ap.add_argument("--logo-cache", default=None, help="folder that keeps downloaded logos between runs")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    fresh_dir(out)
    report = {"vendored": [], "failed": [], "build": {}}
    t = time.time()
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(out, "static"), ignore=shutil.ignore_patterns(*SKIP))
    vendor_static(os.path.join(out, "static"), report)
    bundle_logos(os.path.join(out, "static"), report, a.logo_cache)
    os.makedirs(os.path.join(out, "data"))
    for n in sorted(os.listdir(os.path.join(ROOT, "data"))):
        if n.endswith(".json"):
            shutil.copy2(os.path.join(ROOT, "data", n), os.path.join(out, "data", n))
    shutil.copy2(os.path.join(ROOT, "agent_schema.json"), os.path.join(out, "agent_schema.json"))
    os.makedirs(os.path.join(out, "store"))
    shutil.copyfile(a.store, os.path.join(out, "store", "sameplant.rl"))
    meta = a.meta or os.path.join(os.path.dirname(os.path.abspath(a.store)), "build-meta.json")
    if os.path.exists(meta):
        shutil.copyfile(meta, os.path.join(out, "store", "build-meta.json"))
    report["build"] = {"store_sha256": sha256(a.store), "store_bytes": os.path.getsize(a.store),
                       "commit": os.environ.get("GITHUB_SHA", ""), "ref": os.environ.get("GITHUB_REF_NAME", ""),
                       "made": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()) + " UTC"}
    with open(os.path.join(out, "desktop-build.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    size = sum(os.path.getsize(os.path.join(d, n)) for d, _, ns in os.walk(out) for n in ns)
    print(f"payload: {out} ({size / 1e6:.0f} MB) in {time.time() - t:.0f} s; vendored {len(report['vendored'])} files, "
          f"{report['pages_rewritten']} pages rewritten, {len(report['failed'])} failed")
    lg = report["logos"]
    print(f"logos: {lg['entries']} entries, {lg['local']} already local, {lg['bundled']} copied from Wikimedia Commons, "
          f"{lg['failed']} failed")
    for x in report["failed"]:
        print("  not vendored:", x["url"], x["error"])
    for x in report["logos_failed"]:
        print("  logo not copied:", x["key"], x["url"], x["error"])
    remote = lg["bundled"] + lg["failed"]
    too_many = remote and lg["failed"] > 0.1 * remote
    return 1 if (a.strict and (report["failed"] or too_many)) else 0


if __name__ == "__main__":
    sys.exit(main())
