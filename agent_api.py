"""Same Plant recall agent, LOCAL app (./run.sh). Two providers:
- AGENT_PROVIDER=openrouter (default): shared core in agent_core.py, Relate CLI --read-only on store/agent-ro.rl.
- AGENT_PROVIDER=claude: Claude Code headless on Relate's MCP server (read-only copy), built-in tools disabled.

POST /api/agent/ask {question}   -> {id, provider}
GET  /api/agent/run/{id}?since=n -> events so far (tool calls with their Cypher, rows, texts, final answer)
GET  /api/agent/status           -> provider, busy, queue, hourly count
GET  /api/agent/memory           -> last runs, read back from (:AgentRun) nodes in the app store

At the end of a run, the backend writes (:AgentRun)-[:RAN]->(:AgentQuery) and (:AgentRun)-[:ABOUT]->(entity)
into the app store through the app's own Relate connection (parameters only).
"""
import json, os, re, signal, subprocess, tempfile, threading, time

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import agent_core as core

router = APIRouter()

HERE = os.path.dirname(os.path.abspath(__file__))
PROVIDER = os.environ.get("AGENT_PROVIDER", "openrouter").strip().lower()
RO_STORE = core.ensure_store_copy(os.path.join(HERE, "store", "agent-ro.rl"))  # read-only copy for the agent
KEY = core.openrouter_key()  # OPENROUTER_API_KEY or OPENROUTER_API_KEY_FILE
CWD = os.environ.get("AGENT_CWD") or tempfile.mkdtemp(prefix="sameplant-agent-")  # neutral folder: no CLAUDE.md
RUN_LOGS = os.environ.get("AGENT_LOG_DIR", os.path.join(HERE, "runs"))
MCP_CONFIG = os.path.join(CWD, "mcp.json")  # written at start: Relate's MCP server, read-only, on RO_STORE
CLAUDE = os.environ.get("CLAUDE_BIN") or "claude"
TOOLS = "mcp__sameplant__get_schema,mcp__sameplant__read_cypher"


class Ask(BaseModel):
    question: str


def _db(cypher, params=None):
    import app as _app  # the app module is fully loaded by the time a request comes in
    rows, _ms = _app.run(cypher, params)
    return rows


def _memory_context():
    """Past runs read back from the graph, injected into the next run: the agent remembers what it already found."""
    try:
        rows = _db("MATCH (a:AgentRun) RETURN a.id AS id, a.question AS question, a.at AS at, a.answer AS answer "
                   "ORDER BY at DESC LIMIT 3")
    except Exception:
        return [], ""
    if not rows:
        return [], ""
    lines = []
    for r in rows:
        ans = " ".join(re.sub(r"```.*?```", "", r["answer"] or "", flags=re.S).split())[:280]
        lines.append(f"- Q: {r['question']} | A: {ans}")
    return rows, ("\nAgent memory (your previous runs, stored as (:AgentRun) nodes in the graph). "
                  "Reuse them if relevant, but re-check with Cypher:\n" + "\n".join(lines))


def _entities(answer):
    rec, pla, bar = core.cited_ids(answer)
    out = {"recalls": [], "plants": [], "products": []}
    if rec:
        out["recalls"] = [r["id"] for r in _db("MATCH (r:Recall) WHERE r.id IN $ids RETURN r.id AS id", {"ids": rec})]
    if pla:
        out["plants"] = [r["code"] for r in _db("MATCH (p:Plant) WHERE p.code IN $ids RETURN p.code AS code", {"ids": pla})]
    if bar:
        out["products"] = [r["code"] for r in _db("MATCH (p:Product) WHERE p.code IN $ids RETURN p.code AS code",
                                                    {"ids": bar})]
    return out


def _remember(run):
    """Write the run back into the graph: (:AgentRun)-[:RAN]->(:AgentQuery), (:AgentRun)-[:ABOUT]->(entity)."""
    ents = _entities(run["answer"])
    _db("CREATE (:AgentRun {id: $id, question: $question, answer: $answer, at: $at, n_queries: $n, seconds: $s})",
        {"id": run["id"], "question": run["question"][:300], "answer": run["answer"][:1200], "at": run["at"],
         "n": run["n_queries"], "s": run["seconds"]})
    for i, c in enumerate(run["queries"], 1):
        _db("MATCH (a:AgentRun {id: $id}) CREATE (a)-[:RAN]->(:AgentQuery {cypher: $c, step: $i})",
            {"id": run["id"], "c": c, "i": i})
    for label, key, ids in (("Recall", "id", ents["recalls"]), ("Plant", "code", ents["plants"]),
                            ("Product", "code", ents["products"])):
        for v in ids:
            _db(f"MATCH (a:AgentRun {{id: $id}}), (e:{label} {{{key}: $v}}) CREATE (a)-[:ABOUT]->(e)",
                {"id": run["id"], "v": v})
    return ents, True


def _rows_of(content):
    """Number of rows in an MCP tool result, plus a short preview."""
    text = ""
    if isinstance(content, list):
        text = "".join(c.get("text", "") for c in content if isinstance(c, dict))
    elif isinstance(content, str):
        text = content
    try:
        j = json.loads(text)
    except Exception:
        return None, None, text[:300]
    if isinstance(j, dict) and isinstance(j.get("rows"), list):
        return len(j["rows"]), j.get("elapsed_ms"), json.dumps(j["rows"][:3], ensure_ascii=False)[:400]
    if isinstance(j, dict):  # get_schema: one entry per label
        labels = [k for k, v in j.items() if isinstance(v, dict) and v.get("type") == "node"]
        return len(labels), None, ", ".join(labels)[:300]
    return None, None, text[:300]


def _worker_claude(svc, run):
    os.makedirs(CWD, exist_ok=True)
    os.makedirs(RUN_LOGS, exist_ok=True)
    past, mem = _memory_context()
    if past:
        svc.event(run, "memory", runs=len(past), questions=[p["question"] for p in past])
    cmd = [CLAUDE, "-p", run["question"] + "\n\nAnswer in English.",
           "--append-system-prompt", core.SYSTEM + mem,
           "--mcp-config", MCP_CONFIG, "--strict-mcp-config",
           "--tools", "", "--allowedTools", TOOLS,
           "--output-format", "stream-json", "--verbose"]
    log = open(os.path.join(RUN_LOGS, run["id"] + ".jsonl"), "w")
    try:
        proc = subprocess.Popen(cmd, cwd=CWD, env=dict(os.environ, RELATE_TELEMETRY="0"), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    except Exception:
        log.close()
        return svc.finalize(run, None, message="Could not start the agent.")

    def watchdog():
        if proc.poll() is None:
            run["timed_out"] = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
    timer = threading.Timer(core.MAX_SECONDS, watchdog); timer.daemon = True; timer.start()
    tools, result = {}, None
    try:
        for line in proc.stdout:
            log.write(line)
            try:
                e = json.loads(line)
            except Exception:
                continue
            t = e.get("type")
            if t == "system" and e.get("subtype") == "init":
                svc.event(run, "init", model=e.get("model"), tools=e.get("tools"))
            elif t == "assistant":
                for c in e.get("message", {}).get("content", []):
                    if c.get("type") == "tool_use":
                        name = c.get("name", "").replace("mcp__sameplant__", "")
                        cy = (c.get("input") or {}).get("statement") or (c.get("input") or {}).get("query") or ""
                        tools[c.get("id")] = name
                        if name == "read_cypher":
                            run["queries"].append(cy)
                        svc.event(run, "tool", id=c.get("id"), name=name, cypher=cy)
                    elif c.get("type") == "text" and c.get("text", "").strip():
                        svc.event(run, "text", text=c["text"])
            elif t == "user":
                content = e.get("message", {}).get("content", [])
                for c in content if isinstance(content, list) else []:
                    if isinstance(c, dict) and c.get("type") == "tool_result":
                        rows, ms, preview = _rows_of(c.get("content"))
                        svc.event(run, "tool_result", id=c.get("tool_use_id"), name=tools.get(c.get("tool_use_id")),
                                  rows=rows, ms=ms, error=bool(c.get("is_error")), preview=preview)
            elif t == "result":
                result = e
        proc.wait(timeout=10)
    except Exception:
        pass
    finally:
        timer.cancel(); log.close()
    if run.get("timed_out"):
        svc.finalize(run, None, timeout=True)
    elif result and not result.get("is_error") and result.get("result"):
        svc.finalize(run, result["result"])
    else:
        svc.finalize(run, None)


if PROVIDER == "claude":
    os.makedirs(CWD, exist_ok=True)
    with open(MCP_CONFIG, "w") as f:
        json.dump({"mcpServers": {"sameplant": {
            "command": core.RELATE_BIN,
            "args": ["serve", "--database", RO_STORE, "--read-only", "--mcp", "stdio"],
            "env": {"RELATE_TELEMETRY": "0"}}}}, f)
    SVC = core.AgentService("claude", _worker_claude, queue_max=0, per_hour=12, on_done=_remember)
else:
    os.makedirs(RUN_LOGS, exist_ok=True)
    SVC = core.AgentService("openrouter", core.openrouter_worker(KEY, RO_STORE, _memory_context,
                                                                 os.path.join(RUN_LOGS, "openrouter-local.jsonl")),
                            queue_max=3, per_hour=30, on_done=_remember)


@router.post("/api/agent/ask")
def ask(body: Ask):
    code, out = SVC.ask(body.question)
    return JSONResponse(out, status_code=code)


@router.get("/api/agent/run/{rid}")
def get_run(rid: str, since: int = 0):
    out = SVC.get(rid, since)
    if out is None:
        raise HTTPException(404, "Unknown run.")
    return out


@router.get("/api/agent/status")
def status():
    return SVC.status()


@router.get("/api/agent/memory")
def memory(limit: int = 8):
    limit = max(1, min(limit, 20))
    runs = _db("MATCH (a:AgentRun) RETURN a.id AS id, a.question AS question, a.answer AS answer, a.at AS at, "
               "a.n_queries AS n_queries, a.seconds AS seconds ORDER BY at DESC LIMIT $limit", {"limit": limit})
    for r in runs:
        p = {"id": r["id"]}
        r["recalls"] = [x["v"] for x in _db("MATCH (:AgentRun {id: $id})-[:ABOUT]->(e:Recall) RETURN e.id AS v", p)]
        r["plants"] = [x["v"] for x in _db("MATCH (:AgentRun {id: $id})-[:ABOUT]->(e:Plant) RETURN e.code AS v", p)]
        r["products"] = [x["v"] for x in _db("MATCH (:AgentRun {id: $id})-[:ABOUT]->(e:Product) RETURN e.code AS v", p)]
        steps = _db("MATCH (:AgentRun {id: $id})-[:RAN]->(q:AgentQuery) RETURN count(q) AS n", p)
        r["stored_queries"] = steps[0]["n"] if steps else 0
        prose = re.sub(r"```.*?```", "", r.pop("answer") or "", flags=re.S).strip()
        r["short"] = " ".join(prose.split())[:220]
    total = _db("MATCH (a:AgentRun) RETURN count(a) AS n")
    return {"runs": runs, "total": total[0]["n"] if total else 0, "source": "graph",
            "cypher": "MATCH (a:AgentRun)-[:ABOUT]->(e) RETURN a.question, labels(e), e LIMIT 25"}
