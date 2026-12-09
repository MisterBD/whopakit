"""Gather what the desktop app bundles, so that it works with no network at all.

    python desktop/prepare_payload.py --store store/sameplant.rl --out desktop/build/payload [--meta store/build-meta.json]

Writes OUT/static (a copy of static/ where every CDN script and Google Fonts stylesheet is downloaded once into
static/_vendor/ and the pages point there), OUT/data/*.json (the side files app.py reads; not the raw extracts),
OUT/store/sameplant.rl (+ build-meta.json), OUT/agent_schema.json and OUT/desktop-build.json (what was vendored, sizes,
checksums), read by the packaged app's health route and by the build report.

A file that cannot be downloaded keeps its CDN address (that page then needs the network for it) and is listed under
"failed"; --strict turns that into an error.
"""
import argparse, hashlib, html, json, os, re, shutil, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = ".whopakit-payload"
TEXT = (".html", ".js", ".mjs", ".css")
CDN_RE = re.compile(r"https://(?:cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com|unpkg\.com)/[^\s\"'`()<>\\]+")
FONTS_RE = re.compile(r"https://fonts\.googleapis\.com/css2?\?[^\s\"'`()<>\\]+")
GSTATIC_RE = re.compile(r"url\((https://fonts\.gstatic\.com/[^)\s]+)\)")
SKIP = ("__pycache__", "*.pyc", ".DS_Store", "shots", "logo-proposals")
# a recent desktop browser: Google Fonts then answers with woff2 files and unicode-range subsets
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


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
    ap.add_argument("--strict", action="store_true", help="fail when a CDN file cannot be downloaded")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    fresh_dir(out)
    report = {"vendored": [], "failed": [], "build": {}}
    t = time.time()
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(out, "static"), ignore=shutil.ignore_patterns(*SKIP))
    vendor_static(os.path.join(out, "static"), report)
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
    for x in report["failed"]:
        print("  not vendored:", x["url"], x["error"])
    return 1 if (a.strict and report["failed"]) else 0


if __name__ == "__main__":
    sys.exit(main())
