"""House style: no em dash (U+2014) and no en dash (U+2013) in anything we wrote (code, interface texts, docs).

Third-party records are left as published (data/: Open Food Facts, RappelConso, official lists); the app replaces
long dashes in every answer at run time (app.py, _clean).

Usage: python scripts/check_dashes.py      Exit code 1 with the list of lines when one is found.
"""
import os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = ("data/", ".git/", ".venv/", "store/", "node_modules/", "static/play/vendor/")  # vendored third-party code stays byte for byte
TEXT = (".py", ".md", ".txt", ".html", ".js", ".css", ".json", ".yml", ".yaml", ".sh", ".svg", ".ini", ".toml", ".cfg")
BAD = (chr(0x2014), chr(0x2013))  # em dash, en dash


def files():
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
        if any(out):
            return [f for f in out if f]
    except (OSError, subprocess.CalledProcessError):
        pass
    found = []
    for d, _, names in os.walk(ROOT):
        found += [os.path.relpath(os.path.join(d, n), ROOT).replace(os.sep, "/") for n in names]
    return found


bad = []
for f in sorted(files()):
    if f.startswith(SKIP_DIRS) or not f.endswith(TEXT) or not os.path.exists(os.path.join(ROOT, f)):
        continue
    with open(os.path.join(ROOT, f), encoding="utf-8", errors="replace") as fh:
        for i, line in enumerate(fh, 1):
            if any(c in line for c in BAD):
                bad.append(f"{f}:{i}: {line.strip()[:120]}")
print("\n".join(bad) if bad else "No em or en dash in the files we wrote.")
sys.exit(1 if bad else 0)
