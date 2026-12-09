"""Tests run on a COPY of examples/morbier.rl (the app opens its store read-write), no full store, no network.

The app module reads SP_STORE when it is imported, so the copy is made and the environment set here, before any
test module imports app.
"""
import os, shutil, sys, tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
_TMP = tempfile.mkdtemp(prefix="whopakit-tests-")
shutil.copyfile(os.path.join(ROOT, "examples", "morbier.rl"), os.path.join(_TMP, "morbier.rl"))
os.environ["SP_STORE"] = os.path.join(_TMP, "morbier.rl")
os.environ["AGENT_CWD"] = _TMP          # the agent router writes its MCP config here, not in the repository
os.environ["AGENT_LOG_DIR"] = _TMP
os.environ["RELATE_TELEMETRY"] = "0"
os.environ.pop("OPENROUTER_API_KEY", None)
os.environ.pop("OPENROUTER_API_KEY_FILE", None)


@pytest.fixture(scope="session")
def app_module():
    import app
    app.off_lookup = lambda code: None   # products outside the graph: no live Open Food Facts call in tests
    yield app
    app._exec.submit(app._db.close).result()   # close in the thread that owns the connection
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(scope="session")
def client(app_module):
    from fastapi.testclient import TestClient
    return TestClient(app_module.app)
