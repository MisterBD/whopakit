"""Same Plant recall agent, PUBLIC instance (127.0.0.1, port 8001 by default). Run with ./run_public.sh.

Only four routes, all under /api/agent/: POST ask, GET run/{id}, GET status, GET memory. No static files, no docs.
Model: OpenRouter (OPENROUTER_MODEL, DeepSeek by default). No path to Claude Code. The only subprocess is the Relate CLI in
--read-only mode on store/agent-public-ro.rl. Run memory goes to a separate small writable store,
store/agent-public-memory.rl, holding only (:AgentRun), (:AgentQuery) and (:Entity {kind, id}) nodes.
"""
import concurrent.futures, json, os, re, threading

os.environ["RELATE_TELEMETRY"] = "0"
import relate
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import agent_core as core

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_STORE = core.ensure_store_copy(os.path.join(HERE, "store", "agent-public-ro.rl"))
MEMORY_STORE = os.path.join(HERE, "store", "agent-public-memory.rl")
SNAPSHOT = os.path.join(HERE, "static", "agent", "memory-snapshot.json")
JOURNAL = os.path.join(HERE, "agent-public-runs.jsonl")
KEY = core.openrouter_key()  # OPENROUTER_API_KEY or OPENROUTER_API_KEY_FILE

# Writable memory store: one dedicated thread owns the connection (Relate connections are thread-affine).
_mexec = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="memory")
_mdb = _mexec.submit(relate.connect, MEMORY_STORE).result()
_mlock = threading.Lock()


def mem(cypher, params=None):
    def go():
        return [{k: r[k] for k in r.keys()} for r in _mdb.execute(cypher, params or {})]
    with _mlock:
        return _mexec.submit(go).result()


def remember(run):
    """(:AgentRun)-[:RAN]->(:AgentQuery), (:AgentRun)-[:ABOUT]->(:Entity {kind, id}); parameters only."""
    ents = core.verify_entities_cli(run["answer"], DATA_STORE)
    mem("CREATE (:AgentRun {id: $id, question: $q, answer: $a, at: $at, n_queries: $n, seconds: $s})",
        {"id": run["id"], "q": run["question"][:300], "a": run["answer"][:1200], "at": run["at"],
         "n": run["n_queries"], "s": run["seconds"]})
    for i, c in enumerate(run["queries"][:12], 1):
        mem("MATCH (a:AgentRun {id: $id}) CREATE (a)-[:RAN]->(:AgentQuery {cypher: $c, step: $i})",
            {"id": run["id"], "c": (c or "")[:2000], "i": i})
    for kind, ids in (("recall", ents["recalls"]), ("plant", ents["plants"]), ("product", ents["products"])):
        for v in ids[:30]:
            if not mem("MATCH (e:Entity {kind: $k, id: $v}) RETURN e.id AS id", {"k": kind, "v": v}):
                mem("CREATE (:Entity {kind: $k, id: $v})", {"k": kind, "v": v})
            mem("MATCH (a:AgentRun {id: $id}), (e:Entity {kind: $k, id: $v}) CREATE (a)-[:ABOUT]->(e)",
                {"id": run["id"], "k": kind, "v": v})
    return ents, True


def memory_runs(limit=8):
    runs = mem("MATCH (a:AgentRun) RETURN a.id AS id, a.question AS question, a.answer AS answer, a.at AS at, "
               "a.n_queries AS n_queries, a.seconds AS seconds ORDER BY at DESC LIMIT $limit", {"limit": limit})
    for r in runs:
        ents = mem("MATCH (:AgentRun {id: $id})-[:ABOUT]->(e:Entity) RETURN e.kind AS k, e.id AS v", {"id": r["id"]})
        r["recalls"] = [e["v"] for e in ents if e["k"] == "recall"]
        r["plants"] = [e["v"] for e in ents if e["k"] == "plant"]
        r["products"] = [e["v"] for e in ents if e["k"] == "product"]
        n = mem("MATCH (:AgentRun {id: $id})-[:RAN]->(q:AgentQuery) RETURN count(q) AS n", {"id": r["id"]})
        r["stored_queries"] = n[0]["n"] if n else 0
        prose = re.sub(r"```.*?```", "", r.pop("answer") or "", flags=re.S).strip()
        r["short"] = " ".join(prose.split())[:220]
    return runs


def memory_context():
    try:
        runs = memory_runs(3)
    except Exception:
        runs = []
    if not runs:
        return core.memory_from_snapshot(SNAPSHOT)()
    lines = [f"- Q: {r['question']} | A: {r['short'][:280]}" for r in runs]
    return runs, ("\nAgent memory (your previous runs, stored as (:AgentRun) nodes). Reuse them if relevant, "
                  "but re-check with Cypher:\n" + "\n".join(lines))


SVC = core.AgentService("openrouter", core.openrouter_worker(KEY, DATA_STORE, memory_context),
                        queue_max=3, per_hour=30, per_client_hour=6, on_done=remember, journal=JOURNAL)

app = FastAPI(title="Same Plant agent", docs_url=None, redoc_url=None, openapi_url=None)
from fastapi.middleware.cors import CORSMiddleware
# ALLOWED_ORIGINS: comma-separated origins allowed to call this API from a browser (e.g. a static copy of the
# app on another domain). Empty by default: same-origin only.
ORIGINS = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"], allow_headers=["Content-Type"], allow_credentials=False)


class Ask(BaseModel):
    question: str


def _client(request: Request):
    fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return fwd or (request.client.host if request.client else "unknown")


@app.post("/api/agent/ask")
def ask(body: Ask, request: Request):
    if not KEY:
        return JSONResponse({"detail": "The live agent is not available right now. Replay a recorded run."},
                            status_code=503)
    code, out = SVC.ask(body.question, _client(request))
    return JSONResponse(out, status_code=code)


@app.get("/api/agent/run/{rid}")
def get_run(rid: str, since: int = 0):
    out = SVC.get(rid[:32], since)
    if out is None:
        return JSONResponse({"detail": "Unknown run."}, status_code=404)
    return out


@app.get("/api/agent/status")
def status():
    s = SVC.status()
    s["available"] = bool(KEY)
    return s


@app.get("/api/agent/memory")
def memory(limit: int = 8):
    limit = max(1, min(limit, 20))
    try:
        runs = memory_runs(limit)
        total = mem("MATCH (a:AgentRun) RETURN count(a) AS n")[0]["n"]
    except Exception:
        runs, total = [], 0
    if runs:
        return {"runs": runs, "total": total, "source": "graph",
                "cypher": "MATCH (a:AgentRun)-[:ABOUT]->(e:Entity) RETURN a.question, e.kind, e.id LIMIT 25"}
    try:
        with open(SNAPSHOT) as f:
            snap = json.load(f)
        snap["source"] = "snapshot"
        return snap
    except Exception:
        return {"runs": [], "total": 0, "source": "empty"}
