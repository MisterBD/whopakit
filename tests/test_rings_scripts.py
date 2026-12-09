"""The rings backtest and its separate recount (scripts/rings_backtest.py, scripts/verify_rings.py) on a copy of the
committed example store, opened read only. The example has one plant and no group or ingredient layer, so every ring
is empty there: this checks that both scripts run, write the same table and agree. The numbers of the full store are
in docs/rings/."""
import hashlib, json, os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROWS = {"ring1_same_plant", "ring2_contaminant", "ring2_allergen", "ring3_same_group"}
COLUMNS = ["every_notice", "one_per_episode", "conservative_per_episode"]
CELL = {"lift", "lift_ci", "observed", "expected", "units", "events", "controls", "controls_with_a_notice"}


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def run(*args):
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, timeout=120,
                          env=dict(os.environ, RELATE_TELEMETRY="0"))


def test_rings_backtest_and_its_separate_recount_agree_on_the_example(tmp_path):
    store = tmp_path / "morbier.rl"
    shutil.copyfile(os.path.join(ROOT, "examples", "morbier.rl"), store)
    before = sha(store)
    rings, check = tmp_path / "rings.json", tmp_path / "verify-rings.json"

    r = run("scripts/rings_backtest.py", str(store), "-o", str(rings), "--boot", "100")
    assert r.returncode == 0, r.stdout + r.stderr
    out = json.load(open(rings, encoding="utf-8"))
    assert out["store"] == {"file": "morbier.rl", "bytes": os.path.getsize(store), "sha256": before,
                            "opened": "read_only=True"}
    assert out["command"].startswith("RELATE_TELEMETRY=0 python scripts/rings_backtest.py morbier.rl -o rings.json")
    assert out["table"]["columns"] == COLUMNS and set(out["table"]["rows"]) == ROWS
    for row in out["table"]["rows"].values():
        for col in COLUMNS:
            assert CELL <= set(row[col]) and row[col]["source"].startswith("summary.")
    assert {"ring1_same_plant", "ring3_same_group", "ring2_contaminant_strict_graph",
            "ring2_allergen_strict_graph"} <= set(out["summary"])
    assert {"wave_symmetric", "other_hazard_only"} <= set(out["ring2"]["strict_graph"]["lookback_60"]["contaminant"])

    v = run("scripts/verify_rings.py", str(store), str(rings), "-o", str(check))
    assert v.returncode == 0, v.stdout + v.stderr
    ver = json.load(open(check, encoding="utf-8"))
    assert ver["params"]["bootstrap"] == 100  # taken from the reference, so the intervals can match
    assert ver["table"]["columns"] == COLUMNS and set(ver["table"]["rows"]) == ROWS
    c = ver["comparison"]
    assert c["same_store"] and c["differences"] == 0 and c["identical"] == c["checks"] >= 50
    assert sha(store) == before  # read only: not a byte changed
