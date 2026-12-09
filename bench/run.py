"""Graph tools vs web search: the same model answers the same 25 food questions in two arms.

  graph : function calling over the live MCP servers (6 Whopakit food tools at /tools/mcp + Relate's own get_schema and
          read_cypher at /mcp), JSON-RPC over HTTPS, at most 8 tool turns per question.
  web   : the same model with OpenRouter's web search server tool (openrouter:web_search, Exa engine, up to 5 searches
          of 5 results, our own published pages excluded), none of our tools.

Usage (from this folder, stdlib only):
  python3 run.py                                   # openai/gpt-6.2-sol, both arms, all questions, then grade
  python3 run.py --model anthropic/claude-sonnet-5.5
  python3 run.py --only Q01,Q16 --arms graph       # subset
The published run (RESULTS.md): openai/gpt-6.2-sol on all 25 questions, both arms; anthropic/claude-sonnet-5.5 on
Q02,Q07,Q16,Q17,Q18,Q19 (the first six list-and-count questions), both arms.
Answers already on disk are skipped (resumable); --force reruns them.
OpenRouter key: env OPENROUTER_API_KEY, else the `openrouter.key` field of the JSON file in env OPENROUTER_KEY_FILE.
Budget: every call's usage.cost goes to costlog.jsonl; no new call starts once the logged total would pass
BENCH_BUDGET_USD (default 3.00) minus a 0.05 reserve.
"""
import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.environ.get("WHOPAKIT_LIVE", "https://mcp.whopakit.org")
OR_URL = "https://openrouter.ai/api/v1/chat/completions"
BUDGET = float(os.environ.get("BENCH_BUDGET_USD", "3.00"))
RESERVE = 0.05
COSTLOG = os.path.join(HERE, "costlog.jsonl")
MAX_TOOL_TURNS = 8
MAX_TOOL_CHARS = 12000
# Web arm: Exa engine, because OpenAI's native search ignores excluded_domains. Our own published material (repo,
# demo, Devpost page, VM) is excluded: in a pilot with native search the model quoted the "142 sister products" of
# our README instead of finding it on the open web. max_uses 5: a budget cap (each Exa search costs about 0.007 USD
# plus its tokens); the graph arm may use up to 8 tool turns but needed at most 5 in practice.
EXCLUDED = ["github.com", "githubusercontent.com", "same-plant.vercel.app", "whopakit.org", "devpost.com", "scw.cloud"]
WEB_TOOL = {"type": "openrouter:web_search", "parameters": {
    "engine": "exa", "max_results": 5, "max_uses": 5, "max_characters": 2000, "excluded_domains": EXCLUDED}}

COMMON = "You answer questions about food products, the plants that make them and official food recalls."
SYSTEM = {
    "graph": COMMON + " Use the tools you are given. Answer only from what the tools return; if the tools cannot tell, "
                      "say you don't know.",
    "web": COMMON + " Use web search. Answer only from what you find; if you cannot find it, say you don't know.",
}
ASK = ("{question}\n\nEnd your reply with a JSON block on its own line: {{\"answer\": <ANSWER>}} where <ANSWER> is "
       "{format}. If you don't know, use {{\"answer\": null}}.")

_lock = threading.Lock()
_spent = None
_key = None


class BudgetStop(Exception):
    pass


def api_key():
    global _key
    if _key is None:
        _key = os.environ.get("OPENROUTER_API_KEY")
        if not _key:
            path = os.environ.get("OPENROUTER_KEY_FILE")
            if not path:
                sys.exit("set OPENROUTER_API_KEY, or OPENROUTER_KEY_FILE (a JSON file with an openrouter.key field)")
            with open(path) as f:
                _key = json.load(f)["openrouter"]["key"]
    return _key


def spent():
    global _spent
    if _spent is None:
        _spent = 0.0
        if os.path.exists(COSTLOG):
            with open(COSTLOG) as f:
                _spent = sum(float(json.loads(l).get("cost") or 0) for l in f if l.strip())
    return _spent


def log_cost(rec):
    global _spent
    with _lock:
        spent()
        _spent += float(rec.get("cost") or 0)
        with open(COSTLOG, "a") as f:
            f.write(json.dumps(rec) + "\n")


def openrouter(body, meta, acc):
    with _lock:
        if spent() + RESERVE > BUDGET:
            raise BudgetStop(f"budget reached: {spent():.4f} of {BUDGET:.2f} USD logged")
    body = {**body, "usage": {"include": True}}
    data = json.dumps(body).encode()
    last = None
    for attempt in range(4):
        req = urllib.request.Request(OR_URL, data, method="POST", headers={
            "Authorization": "Bearer " + api_key(), "Content-Type": "application/json", "X-Title": "graph-vs-web-bench"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                resp = json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:500]
            last = f"HTTP {e.code}: {msg}"
            if e.code in (408, 429, 500, 502, 503, 504):
                time.sleep(5 * (attempt + 1)); continue
            raise RuntimeError(last)
        except (urllib.error.URLError, TimeoutError) as e:
            last = f"network: {e}"
            time.sleep(5 * (attempt + 1)); continue
        if resp.get("error"):
            last = f"API error: {json.dumps(resp['error'])[:500]}"
            time.sleep(5 * (attempt + 1)); continue
        u = resp.get("usage") or {}
        for k, v in (("cost", u.get("cost") or 0), ("prompt_tokens", u.get("prompt_tokens") or 0),
                     ("completion_tokens", u.get("completion_tokens") or 0),
                     ("reasoning_tokens", (u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)):
            acc[k] = acc.get(k, 0) + v
        log_cost({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **meta, "model": body["model"],
                  "cost": u.get("cost") or 0, "prompt_tokens": u.get("prompt_tokens"),
                  "completion_tokens": u.get("completion_tokens"),
                  "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                  "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                  "web_search_requests": (u.get("server_tool_use_details") or {}).get("web_search_requests"),
                  "seconds": round(time.time() - t0, 2)})
        return resp
    raise RuntimeError(f"OpenRouter failed after retries: {last}")


# ---------------------------------------------------------------- MCP over HTTPS (stateless JSON-RPC)
def mcp(endpoint, method, params=None, timeout=60):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    req = urllib.request.Request(LIVE + endpoint, json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "accept": "application/json, text/event-stream"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode()
    if raw.lstrip().startswith(("event:", "data:")):  # SSE framing: keep the last data line
        raw = [l[5:].strip() for l in raw.splitlines() if l.startswith("data:")][-1]
    d = json.loads(raw)
    if "error" in d:
        raise RuntimeError(f"JSON-RPC error: {d['error']}")
    return d["result"]


ROUTE = {}


def graph_tools():
    tools = []
    for endpoint in ("/tools/mcp", "/mcp"):
        for t in mcp(endpoint, "tools/list")["tools"]:
            ROUTE[t["name"]] = endpoint
            tools.append({"type": "function", "function": {
                "name": t["name"], "description": t.get("description", ""),
                "parameters": t.get("inputSchema") or {"type": "object", "properties": {}}}})
    return tools


def run_tool(name, args):
    if name not in ROUTE:
        return f"Error: unknown tool {name}"
    try:
        res = mcp(ROUTE[name], "tools/call", {"name": name, "arguments": args}, timeout=90)
    except Exception as e:
        return f"Error: {e}"
    text = "".join(c.get("text", "") for c in res.get("content") or [] if c.get("type") == "text")
    if name == "read_cypher" and text.startswith("{"):
        try:  # keep what a client needs (rows, error), drop the query plan and timing blob
            d = json.loads(text)
            text = json.dumps({k: d.get(k) for k in ("columns", "rows", "error")}, ensure_ascii=False, default=str)
        except ValueError:
            pass
    if len(text) > MAX_TOOL_CHARS:
        text = text[:MAX_TOOL_CHARS] + f" ... [truncated, {len(text)} chars in total]"
    return text


# ---------------------------------------------------------------- the two arms
def ask_graph(model, qn, tools, extra, acc):
    msgs = [{"role": "system", "content": SYSTEM["graph"]},
            {"role": "user", "content": ASK.format(question=qn["question"], format=qn["format"])}]
    calls, turns, cost_calls = [], 0, 0
    while True:
        body = {"model": model, "messages": msgs, "tools": tools, **extra}
        if turns >= MAX_TOOL_TURNS:
            body["tool_choice"] = "none"
        resp = openrouter(body, {"arm": "graph", "qid": qn["id"], "call": cost_calls}, acc)
        cost_calls += 1
        m = resp["choices"][0]["message"]
        keep = {k: m[k] for k in ("role", "content", "tool_calls", "reasoning_details") if m.get(k) is not None}
        keep.setdefault("content", "")
        msgs.append(keep)
        if m.get("tool_calls") and turns < MAX_TOOL_TURNS:
            turns += 1
            for tc in m["tool_calls"]:
                fn = tc.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except ValueError:
                    args = {}
                out = run_tool(fn.get("name"), args)
                calls.append({"turn": turns, "name": fn.get("name"), "arguments": args, "result_chars": len(out)})
                msgs.append({"role": "tool", "tool_call_id": tc.get("id"), "content": out})
            continue
        return {"final": m.get("content") or "", "tool_turns": turns, "tool_calls": calls, "llm_calls": cost_calls,
                "forced_final": turns >= MAX_TOOL_TURNS, "messages": msgs}


def ask_web(model, qn, extra, acc):
    msgs = [{"role": "system", "content": SYSTEM["web"]},
            {"role": "user", "content": ASK.format(question=qn["question"], format=qn["format"])}]
    resp = openrouter({"model": model, "messages": msgs, "tools": [WEB_TOOL], **extra},
                      {"arm": "web", "qid": qn["id"], "call": 0}, acc)
    m = resp["choices"][0]["message"]
    u = resp.get("usage") or {}
    cites = [{"url": (a.get("url_citation") or a).get("url"), "title": (a.get("url_citation") or a).get("title")}
             for a in m.get("annotations") or [] if a.get("type") == "url_citation"]
    flagged = sorted({c["url"] for c in cites if c.get("url") and any(d in c["url"] for d in EXCLUDED)})
    return {"final": m.get("content") or "", "excluded_domain_citations": flagged, "web_search_requests": (u.get("server_tool_use_details") or {}).get("web_search_requests"),
            "citations": cites, "llm_calls": 1, "messages": msgs + [{k: m.get(k) for k in ("role", "content")}]}


def one(model, arm, qn, tools, extra, outdir, force):
    path = os.path.join(outdir, arm, qn["id"] + ".json")
    if os.path.exists(path) and not force:
        with open(path) as f:
            if json.load(f).get("final") is not None:
                return "skip"
    t0 = time.time()
    rec = {"model": model, "arm": arm, "qid": qn["id"], "question": qn["question"], "settings": extra,
           "web_tool": WEB_TOOL if arm == "web" else None}
    acc = {}
    try:
        rec.update(ask_graph(model, qn, tools, extra, acc) if arm == "graph" else ask_web(model, qn, extra, acc))
    except BudgetStop as e:
        print(f"  {arm} {qn['id']}: STOP {e}", flush=True)
        return "budget"
    except Exception as e:
        rec.update({"final": None, "error": str(e)[:800]})
    rec["seconds"] = round(time.time() - t0, 1)
    cost = acc.get("cost", 0.0)
    rec["cost"] = round(cost, 6)
    rec["usage"] = acc
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)
    print(f"  {arm:5s} {qn['id']}  {rec['seconds']:6.1f}s  {cost:.4f} USD  "
          f"{'ERROR ' + rec['error'][:120] if rec.get('error') else (rec['final'] or '')[-90:].replace(chr(10), ' ')}", flush=True)
    return "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="openai/gpt-6.2-sol")
    ap.add_argument("--arms", default="graph,web")
    ap.add_argument("--only", default="")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--reasoning", default="", help="reasoning effort passed to both arms (empty: provider default)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-grade", action="store_true")
    ap.add_argument("--web-max-uses", type=int, default=5, help="search cap of the web arm (sensitivity checks only)")
    ap.add_argument("--outroot", default="runs", help="where transcripts go; grade.py reads runs/ only")
    a = ap.parse_args()
    with open(os.path.join(HERE, "ground_truth.json")) as f:
        qs = json.load(f)["questions"]
    if a.only:
        keep = set(a.only.split(","))
        qs = [q for q in qs if q["id"] in keep]
    arms = a.arms.split(",")
    extra = {"reasoning": {"effort": a.reasoning}} if a.reasoning else {}
    tools = graph_tools() if "graph" in arms else []
    WEB_TOOL["parameters"]["max_uses"] = a.web_max_uses
    outdir = os.path.join(HERE, a.outroot, a.model.replace("/", "__"))
    print(f"{a.model}: {len(qs)} questions x {arms}, {len(tools)} graph tools, spent so far {spent():.4f} / {BUDGET:.2f} USD",
          flush=True)
    jobs = [(arm, q) for q in qs for arm in arms]
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        res = list(ex.map(lambda j: one(a.model, j[0], j[1], tools, extra, outdir, a.force), jobs))
    print(f"done: {res.count('ok')} run, {res.count('skip')} skipped, {res.count('budget')} stopped by budget; "
          f"logged spend {spent():.4f} USD", flush=True)
    if not a.no_grade and a.outroot == "runs":
        import grade
        grade.main()


if __name__ == "__main__":
    main()
