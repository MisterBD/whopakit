"""The two checking scripts a reviewer runs, on the committed example store (read-only)."""
import os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args):
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, timeout=300,
                          env=dict(os.environ, RELATE_TELEMETRY="0"))


def test_verify_example():
    r = run("scripts/verify.py", "examples/morbier.rl")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count("PASS ") == 3 and "All checks passed." in r.stdout


def test_crosscheck_without_relate_agrees_with_cypher():
    r = run("scripts/crosscheck.py", "examples/morbier.rl")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "29 of 29 French recalls" in r.stdout
