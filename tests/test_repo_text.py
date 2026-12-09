"""Interface texts and repository hygiene: 8 complete languages, valid JSON, no long dashes in what we wrote."""
import glob, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _keys(d, prefix=""):
    out = set()
    for k, v in d.items():
        out |= _keys(v, prefix + k + ".") if isinstance(v, dict) else {prefix + k}
    return out


def test_i18n_files_are_valid_and_complete():
    files = sorted(glob.glob(os.path.join(ROOT, "static", "i18n", "*.json")))
    langs = [os.path.basename(f)[:-5] for f in files]
    assert langs == ["de", "en", "es", "fr", "it", "nl", "pl", "pt"]
    en = _keys(json.load(open(os.path.join(ROOT, "static", "i18n", "en.json"), encoding="utf-8")))
    for f in files:
        missing = en - _keys(json.load(open(f, encoding="utf-8")))
        assert not missing, f"{os.path.basename(f)} misses {sorted(missing)[:5]}"


def test_no_long_dashes():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "check_dashes.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
