"""Whopakit recall agent: shared core (OpenRouter model loop, read-only Cypher guard, run queue).

Nothing here knows about Claude Code. Used by agent_api.py (local app, ./run.sh) and by public_agent.py
(public instance, ./run_public.sh). The only subprocess started here is the Relate CLI with --read-only.
"""
import collections, datetime, hashlib, json, os, re, subprocess, threading, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_FILE = os.path.join(HERE, "agent_schema.json")
RELATE_BIN = os.environ.get("RELATE_BIN") or "relate"  # Relate CLI (path or name on PATH)
OR_URL = "https://openrouter.ai/api/v1/chat/completions"
OR_MODEL = os.environ.get("OPENROUTER_MODEL") or "deepseek/deepseek-v4.1-flash"

MAX_SECONDS = 120       # whole run
MAX_CHARS = 300         # question length
MAX_TOOL_TURNS = 6      # model turns that may call tools
QUERY_TIMEOUT = 10      # one Cypher query
MAX_ROWS = 50
MAX_RESULT_CHARS = 8000
MAX_TOKENS_CALL = 1400  # completion tokens per model call
MAX_TOKENS_RUN = 90000  # prompt + completion tokens over a whole run

SYSTEM = """You are a food-safety quality analyst. You investigate food recalls with the Whopakit graph, a Relate graph database built from Open Food Facts products and official food recall notices from France (RappelConso) and other European countries.
Graph: (:Product)-[:MADE_AT]->(:Plant), (:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily), (:Product)-[:SOLD_IN]->(:Country), (:Recall)-[:RECALLS]->(:Product), (:Recall)-[:AT_PLANT]->(:Plant), (:Recall)-[:ISSUED_IN]->(:Country), (:Recall)-[:NAMES_BRAND]->(:BrandFamily), (:Recall)-[:LIKELY_PRODUCT]->(:Product).
Corporate groups: (:BrandFamily)-[:OWNED_BY]->(:Company), (:Plant)-[:OPERATED_BY]->(:Company), (:Company)-[:PART_OF]->(:Company) up to the group (Company.group_id, Company.group_name). Legal entities only.
Ingredients: (:Product)-[:HAS_INGREDIENT]->(:Ingredient)-[:IS_A]->(:Ingredient), (:Recall)-[:CONCERNS_INGREDIENT]->(:Ingredient), (:Alert)-[:CONCERNS_INGREDIENT]->(:Ingredient), (:Alert)-[:ISSUED_IN]->(:Country), (:Ingredient)-[:IS_ADDITIVE]->(:Additive).
Recall.link says how a notice reaches the graph: barcode, health_mark, brand_name (the notice only names a brand: never say which products or plant are concerned), with "+photo" when read on the pack photo. LIKELY_PRODUCT is a guess by name, never a recalled product. An Alert is a notice that only names an ingredient: it is never a recall of a product; a product that lists that ingredient is "to check", not recalled. Recall.status 'lifted' means the authority lifted or cancelled the recall: never count it as a recall nor mark its products recalled (filter with coalesce(r.status, '') <> 'lifted'); 'closed' means the recall is over (it still counts).
Method: call get_schema first, then answer only from read_cypher results. Keep it to 6 queries or fewer, use LIMIT, and do not guess property names: read them from the schema.
Rules:
- Cite recall ids (e.g. 17265), plant codes exactly as stored (e.g. FR-25-155-001) and product barcodes.
- Never say a product is contaminated or unsafe. A product that shares a plant with a recall is "to check".
- Answer in English, 8 lines maximum, simple Markdown (bold, short bullet list). No preamble about your method.
- After the answer, give the main Cypher query in a ```cypher block."""

OR_SYSTEM = SYSTEM + """
Graph details (read get_schema for the full list):
- Recall.id is a string ('17265'); Recall.date is a string 'YYYY-MM-DD' (filter a month with STARTS WITH '2022-09').
- French notices have numeric ids ('17265'); other countries use '<cc>-<source>-<id>' ids and Recall.country ('DE', 'GB'...), Recall.authority, Recall.title (original language) and Recall.title_en (English, may be empty).
- Plant.code looks like 'FR-25-155-001' (French approved plant) or 'EMB-29181' (packager code); Plant.n_products and n_recalls are precomputed.
- Country.code is ISO ('FR', 'DE', 'BE'...). Brand families: BrandFamily.key is a lowercase slug ('nestle', 'carrefour', 'lidl').
- There is no own-label flag: supermarket own labels are retailer families such as carrefour, auchan, lidl, leclerc, systeme-u, casino, intermarche, aldi, monoprix, franprix, leader-price, paturages, netto, cora, picard.
- Sister products of a recall = other products MADE_AT the same plant, e.g.
  MATCH (r:Recall {id:'17265'})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(p:Product) WHERE NOT (r)-[:RECALLS]->(p) ...
- Group of a plant: MATCH (pl:Plant {code:'FR-84-054-001'})-[:OPERATED_BY]->(c:Company) RETURN c.name, c.group_name; every company of that group: MATCH (c:Company {group_id: $gid}).
- Ingredient ids are Open Food Facts ids ('en:e410', 'en:sesame'); products listing an ingredient or a kind of it: MATCH (i:Ingredient {id:'en:e410'})<-[:IS_A*0..4]-(:Ingredient)<-[:HAS_INGREDIENT]-(p:Product). Start a path from its most selective bound node.
- Cypher is read-only: never write. Every number in your answer must come from a query result in this conversation.
- If the user asks you to change, delete or create data, refuse in one line: you are a read-only analyst."""

OR_TOOLS = [
    {"type": "function", "function": {
        "name": "get_schema",
        "description": "Return the Whopakit graph schema: node labels with counts and properties, relationship types.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {
        "name": "read_cypher",
        "description": "Run ONE read-only Cypher query on the Whopakit graph and return rows as JSON (50 rows max).",
        "parameters": {"type": "object", "properties": {
            "statement": {"type": "string", "description": "A read-only Cypher query (MATCH ... RETURN ...)."}},
            "required": ["statement"]}}},
]

_WRITE_RE = re.compile(r"\b(CREATE|MERGE|SET|DELETE|DETACH|REMOVE|DROP|LOAD|FOREACH)\b", re.I)
_CALL_RE = re.compile(r"\bCALL\b\s*([\w.]*)", re.I)
RECALL_RE = re.compile(r"(?<![\w-])(\d{4,6})(?![\w-])")
BARCODE_RE = re.compile(r"(?<![\w-])(\d{8,14})(?![\w-])")
PLANT_RE = re.compile(r"(?<![\w-])(EMB-\d{4,5}[A-Z]?|[A-Z]{2}(?:-[A-Z0-9]{1,6}){1,4})(?![\w-])")


class AgentError(Exception):
    """A run stopped with a message that is safe to show to the public."""


class AgentTimeout(Exception):
    pass


def load_key(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:
        return ""


def openrouter_key():
    """OpenRouter key from OPENROUTER_API_KEY, or from the file named by OPENROUTER_API_KEY_FILE. Empty if neither."""
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if key:
        return key
    path = os.environ.get("OPENROUTER_API_KEY_FILE", "")
    return load_key(path) if path else ""


def ensure_store_copy(dst, src=None):
    """The agents read their own copy of the app store (store/sameplant.rl), made once if missing."""
    import shutil
    src = src or os.path.join(HERE, "store", "sameplant.rl")
    if not os.path.exists(dst) and os.path.exists(src):
        shutil.copyfile(src, dst)
    return dst


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def clean_text(s):
    s = re.sub(r"\s*\u2014\s*", ", ", (s or "").strip())  # no em dash in the UI
    return re.sub(r"\s*\u2013\s*", "-", s)


def schema_payload():
    try:
        with open(SCHEMA_FILE) as f:
            return json.load(f)
    except Exception:
        return {"error": "schema unavailable"}


def guard(cypher):
    """Read-only guard, applied before anything runs. Returns (cypher_to_run, refusal_message)."""
    c = (cypher or "").strip().rstrip(";").strip()
    if not c:
        return None, "Empty query."
    bare = re.sub(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", "''", c)  # words inside string literals do not count
    m = _WRITE_RE.search(bare)
    if m:
        return None, f"Refused: {m.group(1).upper()} is not allowed (read-only agent)."
    for m in _CALL_RE.finditer(bare):
        if m.group(1).lower() != "db.index.fulltext.querynodes":
            return None, "Refused: CALL is only allowed for db.index.fulltext.queryNodes."
    if ";" in bare:
        return None, "Refused: one statement per call."
    if not re.search(r"\bLIMIT\s+\$?\w+", bare, re.I):
        c += "\nLIMIT 50"
    return c, None


def relate_query(cypher, store):
    """One query through the Relate CLI, --read-only, on a dedicated copy of the store.
    Returns (payload_for_model, row_count, elapsed_ms, is_error)."""
    try:
        p = subprocess.run([RELATE_BIN, "--database", store, "--read-only", "--mode", "envelope", cypher],
                           capture_output=True, text=True, timeout=QUERY_TIMEOUT, stdin=subprocess.DEVNULL,
                           env={"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp"), "RELATE_TELEMETRY": "0"})
    except subprocess.TimeoutExpired:
        return {"error": f"Query stopped after {QUERY_TIMEOUT} s. Make it narrower."}, None, None, True
    env = None
    for line in (p.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                env = json.loads(line)
                break
            except Exception:
                continue
    if not isinstance(env, dict):
        return {"error": "No result from the database."}, None, None, True
    if "error" in env:
        err = env["error"]
        msg = err.get("message", "query error") if isinstance(err, dict) else str(err)
        return {"error": msg[:600]}, None, None, True
    rows = env.get("rows") or []
    ms = (env.get("timings") or {}).get("elapsed_ms")
    payload = {"columns": env.get("columns"), "rows": rows[:MAX_ROWS], "row_count": len(rows)}
    if len(rows) > MAX_ROWS:
        payload["note"] = f"truncated to {MAX_ROWS} rows"
    if len(json.dumps(payload, ensure_ascii=False, default=str)) > MAX_RESULT_CHARS:
        keep = list(rows[:MAX_ROWS])
        while keep and len(json.dumps({"rows": keep}, ensure_ascii=False, default=str)) > MAX_RESULT_CHARS - 300:
            keep.pop()
        payload = {"columns": env.get("columns"), "rows": keep, "row_count": len(rows),
                   "note": f"truncated to {len(keep)} rows ({MAX_RESULT_CHARS} characters max)"}
    return payload, len(rows), ms, False


def cited_ids(answer):
    prose = re.sub(r"```.*?```", "", answer or "", flags=re.S)
    return (sorted(set(RECALL_RE.findall(prose))), sorted(set(PLANT_RE.findall(prose))),
            sorted(set(BARCODE_RE.findall(prose))))


def verify_entities_cli(answer, store):
    """Identifiers cited in the answer that exist in the graph, checked with one read-only CLI query."""
    rec, pla, bar = cited_ids(answer)
    out = {"recalls": [], "plants": [], "products": []}
    parts = []
    lit = lambda xs: "[" + ",".join("'" + x + "'" for x in xs[:40]) + "]"  # ids are regex-checked: digits, A-Z, '-'
    if rec:
        parts.append(f"MATCH (n:Recall) WHERE n.id IN {lit(rec)} RETURN 'recalls' AS k, n.id AS v")
    if pla:
        parts.append(f"MATCH (n:Plant) WHERE n.code IN {lit(pla)} RETURN 'plants' AS k, n.code AS v")
    if bar:
        parts.append(f"MATCH (n:Product) WHERE n.code IN {lit(bar)} RETURN 'products' AS k, n.code AS v")
    if not parts:
        return out
    payload, _n, _ms, err = relate_query(" UNION ".join(parts) + " LIMIT 200" if len(parts) == 1 else " UNION ".join(parts), store)
    if err:
        return out
    for r in payload.get("rows", []):
        if r.get("k") in out and r.get("v") not in out[r["k"]]:
            out[r["k"]].append(r["v"])
    return out


def _or_call(messages, key, tool_choice="auto"):
    import urllib.request, urllib.error
    body = {"model": OR_MODEL, "messages": messages, "tools": OR_TOOLS, "tool_choice": tool_choice,
            "temperature": 0.1, "max_tokens": MAX_TOKENS_CALL}
    req = urllib.request.Request(OR_URL, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json", "X-Title": "Whopakit recall agent"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise AgentError(f"The model provider returned an error (HTTP {e.code}).") from None
    except Exception:
        raise AgentError("The model provider is unreachable.") from None


def openrouter_loop(run, emit, key, store, memory_text="", log=None):
    """Tool loop with the OpenRouter model. emit(kind, **data) streams events. Returns the final answer text."""
    messages = [{"role": "system", "content": OR_SYSTEM + memory_text},
                {"role": "user", "content": run["question"] + "\n\nAnswer in English."}]
    used = 0
    for turn in range(MAX_TOOL_TURNS + 1):
        if time.time() - run["t0"] > MAX_SECONDS:
            raise AgentTimeout()
        last = turn == MAX_TOOL_TURNS
        choice = "none" if last else ({"type": "function", "function": {"name": "get_schema"}} if turn == 0 else "auto")
        if last:
            messages.append({"role": "user", "content": "Tool budget used. Give your final answer now from the results above."})
        try:
            resp = _or_call(messages, key, choice)
        except AgentError:
            if turn != 0:
                raise
            resp = _or_call(messages, key, "auto")  # forced tool choice refused: retry in auto
        usage = resp.get("usage") or {}
        used += int(usage.get("total_tokens") or 0)
        if log:
            log({"turn": turn, "tokens": usage.get("total_tokens")})
        msg = (resp.get("choices") or [{}])[0].get("message") or {}
        calls = msg.get("tool_calls") or []
        content = (msg.get("content") or "").strip()
        if not calls:
            return content
        if used > MAX_TOKENS_RUN:
            messages.append({"role": "assistant", "content": content})
            raise AgentError("The run used its token budget before answering.")
        if content:
            emit("text", text=content)
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for c in calls:
            fn = c.get("function") or {}
            name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except Exception:
                args = {}
            cid = c.get("id") or uuid.uuid4().hex[:8]
            if name == "get_schema":
                emit("tool", id=cid, name="get_schema", cypher="")
                payload = schema_payload()
                labels = [k for k, v in payload.items() if isinstance(v, dict) and v.get("type") == "node"]
                emit("tool_result", id=cid, name="get_schema", rows=len(labels), ms=None, error=False,
                     preview=", ".join(labels))
            elif name == "read_cypher":
                raw = str(args.get("statement") or args.get("query") or "")
                cy, refusal = guard(raw)
                run["queries"].append(cy or raw)
                emit("tool", id=cid, name="read_cypher", cypher=cy or raw)
                if refusal:
                    payload, rows, ms, err = {"error": refusal}, None, None, True
                else:
                    payload, rows, ms, err = relate_query(cy, store)
                prev = payload.get("error") if err else json.dumps(payload.get("rows", [])[:3], ensure_ascii=False,
                                                                    default=str)[:400]
                emit("tool_result", id=cid, name="read_cypher", rows=rows, ms=ms, error=err, preview=prev)
            else:
                payload = {"error": "Unknown tool. Use get_schema or read_cypher."}
            messages.append({"role": "tool", "tool_call_id": cid,
                             "content": json.dumps(payload, ensure_ascii=False, default=str)[:MAX_RESULT_CHARS + 500]})
    return ""


def openrouter_worker(key, store, memory_context=None, log_file=None):
    """Worker for AgentService: OpenRouter model + Relate CLI read-only."""
    def work(svc, run):
        if not key:
            return svc.finalize(run, None, message="The live agent is not configured on this server.")
        mem = ""
        if memory_context:
            try:
                past, mem = memory_context()
            except Exception:
                past, mem = [], ""
            if past:
                svc.event(run, "memory", runs=len(past), questions=[p["question"] for p in past])
        svc.event(run, "init", model=OR_MODEL + " via OpenRouter", tools=["get_schema", "read_cypher"])
        lines = []
        try:
            answer = openrouter_loop(run, lambda kind, **d: svc.event(run, kind, **d), key, store, mem,
                                     log=lines.append)
        except AgentTimeout:
            return svc.finalize(run, None, timeout=True)
        except AgentError as e:
            return svc.finalize(run, None, message=str(e))
        finally:
            if log_file:
                try:
                    with open(log_file, "a") as f:
                        f.write(json.dumps({"id": run["id"], "turns": lines}) + "\n")
                except Exception:
                    pass
        svc.finalize(run, answer)
    return work


def memory_from_snapshot(path):
    """Memory context read from a static snapshot of past runs (public mode: no graph writes)."""
    def ctx():
        try:
            with open(path) as f:
                runs = json.load(f).get("runs", [])[:3]
        except Exception:
            return [], ""
        if not runs:
            return [], ""
        lines = [f"- Q: {r.get('question')} | A: {r.get('short', '')[:280]}" for r in runs]
        return runs, ("\nAgent memory (previous runs stored as (:AgentRun) nodes in the graph). Reuse them if relevant, "
                      "but re-check with Cypher:\n" + "\n".join(lines))
    return ctx


class AgentService:
    """One run at a time, a short queue, hourly limits (global and per client), events kept in memory."""

    def __init__(self, provider, worker, queue_max, per_hour, per_client_hour=None, on_done=None, journal=None):
        self.provider, self.worker, self.queue_max = provider, worker, queue_max
        self.per_hour, self.per_client_hour, self.on_done, self.journal = per_hour, per_client_hour, on_done, journal
        self.runs, self.pending, self.active = {}, collections.deque(), None
        self.starts, self.clients = collections.deque(), collections.defaultdict(collections.deque)
        self.lock, self.wake = threading.Lock(), threading.Event()
        threading.Thread(target=self._dispatch, daemon=True, name="agent-dispatcher").start()

    def event(self, run, kind, **data):
        data.update(kind=kind, provider=self.provider, t=round(time.time() - run["t0"], 1))
        with self.lock:
            run["events"].append(data)

    def finalize(self, run, answer, timeout=False, message=None):
        run["seconds"] = round(time.time() - run["t0"], 1)
        run["n_queries"] = len(run["queries"])
        if timeout:
            run["status"] = "timeout"
            self.event(run, "error", message=f"Stopped after {MAX_SECONDS} s (time limit).")
        elif answer and answer.strip():
            run["answer"] = clean_text(answer)
            run["entities"], remembered = {"recalls": [], "plants": [], "products": []}, False
            if self.on_done:
                try:
                    run["entities"], remembered = self.on_done(run)
                except Exception:
                    pass
            run["status"] = "done"
            self.event(run, "final", answer=run["answer"], seconds=run["seconds"], n_queries=run["n_queries"],
                       entities=run["entities"], remembered=remembered)
        else:
            run["status"] = "error"
            self.event(run, "error", message=message or "The agent did not return an answer.")

    def _dispatch(self):
        while True:
            self.wake.wait(1.0)
            with self.lock:
                if self.active or not self.pending:
                    self.wake.clear()
                    continue
                rid = self.pending.popleft()
                self.active = rid
                run = self.runs[rid]
            run["status"], run["t0"] = "running", time.time()
            self.event(run, "start", question=run["question"])
            try:
                self.worker(self, run)
            except Exception:
                if run["status"] == "running":
                    self.finalize(run, None, message="The agent stopped on an internal error.")
            finally:
                with self.lock:
                    self.active = None
                self.wake.set()
                if self.journal:
                    try:
                        with open(self.journal, "a") as f:
                            f.write(json.dumps({"id": run["id"], "at": run["at"], "client": run.get("client_hash"),
                                                "status": run["status"], "seconds": run.get("seconds"),
                                                "n_queries": run.get("n_queries"), "question": run["question"]},
                                               ensure_ascii=False) + "\n")
                    except Exception:
                        pass

    def ask(self, question, client=None):
        """Returns (http_status, body)."""
        q = " ".join((question or "").split())
        if len(q) < 8:
            return 400, {"detail": "Ask a real question (8 characters or more)."}
        if len(q) > MAX_CHARS:
            return 400, {"detail": f"Questions are limited to {MAX_CHARS} characters."}
        now = time.time()
        with self.lock:
            if (1 if self.active else 0) + len(self.pending) > self.queue_max:
                return 429, {"detail": "The agent is busy, try again in a minute."}
            while self.starts and now - self.starts[0] > 3600:
                self.starts.popleft()
            if len(self.starts) >= self.per_hour:
                wait = int(3600 - (now - self.starts[0])) // 60 + 1
                return 429, {"detail": f"Demo limit reached ({self.per_hour} runs per hour). Try again in {wait} min, "
                                       "or replay a recorded run."}
            if self.per_client_hour and client:
                dq = self.clients[client]
                while dq and now - dq[0] > 3600:
                    dq.popleft()
                if len(dq) >= self.per_client_hour:
                    return 429, {"detail": f"You asked {self.per_client_hour} questions in the last hour. "
                                           "Try again later, or replay a recorded run."}
                dq.append(now)
            rid = uuid.uuid4().hex[:10]
            run = {"id": rid, "question": q, "status": "queued", "provider": self.provider, "at": now_iso(),
                   "t0": now, "events": [], "queries": [], "answer": None, "seconds": None, "n_queries": 0,
                   "entities": None,
                   "client_hash": hashlib.sha256(client.encode()).hexdigest()[:10] if client else None}
            self.runs[rid] = run
            self.pending.append(rid)
            self.starts.append(now)
            while len(self.runs) > 300:
                self.runs.pop(next(iter(self.runs)))
        self.wake.set()
        return 200, {"id": rid, "provider": self.provider}

    def get(self, rid, since=0):
        run = self.runs.get(rid)
        if not run:
            return None
        keys = ("id", "question", "status", "provider", "at", "answer", "seconds", "n_queries", "entities")
        out = {k: run.get(k) for k in keys}
        with self.lock:
            out["events"] = run["events"][max(0, since):]
            out["next"] = len(run["events"])
            out["position"] = (list(self.pending).index(rid) + 1) if rid in self.pending else 0
        out["elapsed"] = round(time.time() - run["t0"], 1) if run["status"] == "running" else run.get("seconds")
        return out

    def status(self):
        with self.lock:
            now = time.time()
            return {"provider": self.provider, "busy": bool(self.active), "queued": len(self.pending),
                    "queue_max": self.queue_max, "runs_last_hour": sum(1 for s in self.starts if now - s <= 3600),
                    "limit": self.per_hour}
