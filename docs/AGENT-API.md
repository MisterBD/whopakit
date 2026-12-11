# Whopakit agent API (`/api/agent/`)

Two servers expose the same routes and the same response shapes:

| Instance | Address | Model | Memory written to |
|---|---|---|---|
| Local app | 127.0.0.1:8000 (`./run.sh`, app.py + agent_api.py) | `AGENT_PROVIDER=openrouter` (default) or `AGENT_PROVIDER=claude` (Claude Code + Relate MCP, local only) | the app store `store/sameplant.rl` (`(:AgentRun)-[:ABOUT]->(:Recall/:Plant/:Product)`) |
| **Public** | **127.0.0.1:8001** (`./run_public.sh`, public_agent.py) | OpenRouter, `OPENROUTER_MODEL` (default `deepseek/deepseek-v4.1-flash`) | small separate store `store/agent-public-memory.rl` (`(:AgentRun)`, `(:AgentQuery)`, `(:Entity {kind, id})`) |

The public instance serves only these four routes. Everything else (including `/`, `/docs`, `/openapi.json`, `/static/...`, `/api/stats`) is a 404. Expose only the `/api/agent/` prefix.

Graph data for the agent: the Relate CLI in `--read-only` mode on a dedicated copy (`store/agent-public-ro.rl` for the public instance, `store/agent-ro.rl` for the local app; each is copied from `store/sameplant.rl` on first start, delete them after a rebuild). The model never sees the key or server paths.

## Configuration (environment variables)

| Variable | Default | Used by |
|---|---|---|
| `RELATE_BIN` | `relate` | path or name of the Relate CLI (`--read-only` queries, and the MCP server in Claude mode) |
| `OPENROUTER_API_KEY` | none | OpenRouter key, read from the environment |
| `OPENROUTER_API_KEY_FILE` | none | alternative: path to a file holding the key (chmod 600) |
| `OPENROUTER_MODEL` | `deepseek/deepseek-v4.1-flash` | model used through OpenRouter |
| `AGENT_PROVIDER` | `openrouter` | local app only: `claude` runs Claude Code headless on Relate's MCP server |
| `CLAUDE_BIN` | `claude` | local app, Claude mode: the Claude Code CLI |
| `AGENT_CWD` | a new temporary folder (`tempfile`) | local app, Claude mode: working folder of Claude Code (no `CLAUDE.md` in it); `mcp.json` is written there |
| `AGENT_LOG_DIR` | `runs/` | local app: run logs (JSON lines) |
| `ALLOWED_ORIGINS` | empty (same origin only) | public instance: comma-separated origins allowed by CORS |

Stores are relative to the repository: `store/sameplant.rl` (built by `python build.py`), `store/agent-ro.rl`, `store/agent-public-ro.rl` and `store/agent-public-memory.rl`.

**Static copy of the app.** The agent page calls the API on its own origin by default. A static copy hosted elsewhere can point it at a public instance by defining, before `agent.js` loads:

```html
<script>window.SAME_PLANT_API_BASE = 'https://agent.example.org';</script>
```

and that instance must list the static copy in `ALLOWED_ORIGINS`. Without a reachable API, the page still replays the recorded runs.

## Bring your own key (in the browser)

The agent page (`static/agent/index.html`, script `static/agent/byok.js`) also runs the agent with no server key: the visitor pastes an OpenRouter key and the tool loop runs in the tab.

- Model calls: `POST https://openrouter.ai/api/v1/chat/completions` from the browser (OpenRouter allows cross-origin calls), `Authorization: Bearer <visitor key>`. Default model `deepseek/deepseek-v4.1-flash`; menu: `anthropic/claude-haiku-5.5`, `openai/gpt-5.6-luna`, `google/gemini-3.8-flash`, or any model id.
- Tools: the 10 food tools of `/tools/mcp`, same names, descriptions and input schemas (`static/agent/mcp-tools.json`, generated from `mcp_tools.py`) and the same outputs, built from the same `/api` routes the MCP server reads (same origin, CDN-cached). Checked on 14 calls: identical to `tools/call` on the MCP server.
- Same limits and rules as the server loop (`agent_core.py`): 6 tool turns, 1,400 output tokens per call, 90,000 tokens and 120 s per run, read-only, cite recall ids, plant codes and barcodes, "to check", never "affected". A link in the answer is kept only if a tool returned that exact URL.
- The key is kept in memory, in `sessionStorage` only if the visitor asks, never in `localStorage`, a URL or a log; nothing is written to the graph.

## Guards (public)
- Read-only: queries containing CREATE, MERGE, SET, DELETE, DETACH, REMOVE, DROP, LOAD, FOREACH, or any CALL except `db.index.fulltext.queryNodes`, are refused before they run; the CLI also runs `--read-only`.
- `LIMIT 50` appended when missing; results cut to 50 rows and 8,000 characters; 10 s per query (killed after).
- 6 tool turns at most, 1,400 completion tokens per model call, 90,000 tokens per run, 120 s per run.
- 1 run at a time, queue of 3 behind it, 30 runs per hour overall, 6 questions per hour per client (first address of `X-Forwarded-For`, else the socket address), question of 8 to 300 characters.
- No OpenRouter key: `POST /api/agent/ask` answers 503 `{"detail": "The live agent is not available right now. Replay a recorded run."}` and `status.available` is false.

## POST /api/agent/ask
Request: `Content-Type: application/json`, body `{"question": "..."}`.

200:
```json
{
  "id": "72deb26a5d",
  "provider": "openrouter"
}
```
400 (too short or too long): `{"detail": "Questions are limited to 300 characters."}`
429 (busy, queue full): `{"detail": "The agent is busy, try again in a minute."}`
429 (hourly limits): `{"detail": "Demo limit reached (30 runs per hour). Try again in 12 min, or replay a recorded run."}` or `{"detail": "You asked 6 questions in the last hour. Try again later, or replay a recorded run."}`
422: body is not `{"question": string}` (FastAPI validation).

## GET /api/agent/run/{id}?since=N
Poll every ~0.7 s. `since` is the number of events already received (use `next` from the previous answer); `events` then holds only the new ones.
`status`: `queued` (then `position` > 0), `running`, `done`, `error`, `timeout`.
Event kinds: `start`, `memory` (past runs loaded as context), `init` (model and tools), `tool` (`name` = `get_schema` or `read_cypher`, `cypher`), `tool_result` (same `id` as its `tool`; `rows`, `ms`, `error`, `preview`), `text` (intermediate model text), `final` (`answer`, `seconds`, `n_queries`, `entities`, `remembered`), `error` (`message`). Every event has `kind`, `t` (seconds since start) and `provider`.

Real example (public instance, events shortened):
```json
{
  "id": "72deb26a5d",
  "question": "Recall 17265 hit a plant. How many other products does that plant make, and how many of them already have their own recall?",
  "status": "done",
  "provider": "openrouter",
  "at": "2026-12-08T16:36:41+00:00",
  "answer": "**Recall 17265** (petit prix Morbier AOP lait cru 180g, 2025-01-29) is linked to plant **FR-25-155-001**.\n\n- The plant makes **142 products** (its precomputed `...",
  "seconds": 13.9,
  "n_queries": 3,
  "entities": {
    "recalls": [
      "17265"
    ],
    "plants": [
      "FR-25-155-001"
    ],
    "products": [
      "3250392551063"
    ]
  },
  "events": [
    {
      "question": "Recall 17265 hit a plant. How many other products does that plant make, and how many of them already have their own recall?",
      "kind": "start",
      "provider": "openrouter",
      "t": 0.0
    },
    {
      "runs": 3,
      "questions": [
        "Recall 17265 hit a plant. Which sister products are sold outside France, and which already have their own recall?",
        "..."
      ],
      "kind": "memory",
      "provider": "openrouter",
      "t": 0.0
    },
    {
      "model": "deepseek/deepseek-v4.1-flash via OpenRouter",
      "tools": [
        "get_schema",
        "read_cypher"
      ],
      "kind": "init",
      "provider": "openrouter",
      "t": 0.0
    },
    {
      "id": "call_ab577b66c9654b25bc0d04ee16670505",
      "name": "get_schema",
      "cypher": "",
      "kind": "tool",
      "provider": "openrouter",
      "t": 1.3
    },
    {
      "id": "call_ab577b66c9654b25bc0d04ee16670505",
      "name": "get_schema",
      "rows": 6,
      "ms": null,
      "error": false,
      "preview": "Brand, BrandFamily, Country, Plant, Product, Recall",
      "kind": "tool_result",
      "provider": "openrouter",
      "t": 1.3
    },
    {
      "id": "call_2935932ef67a442cb26a6f41590563a3",
      "name": "read_cypher",
      "cypher": "MATCH (r:Recall {id:'17265'})-[:AT_PLANT]->(pl:Plant) OPTIONAL MATCH (r)-[:RECALLS]->(rp:Product) RETURN r.id AS recall, r.title AS title, r.date AS date, pl.code AS plant, pl.n_products AS plant_n_products, pl.n_recalls AS plant_n_recalls, collect(DISTINCT rp.code) AS recalled_products\nLIMIT 50",
      "kind": "tool",
      "provider": "openrouter",
      "t": 2.9
    },
    {
      "id": "call_2935932ef67a442cb26a6f41590563a3",
      "name": "read_cypher",
      "rows": 1,
      "ms": 1.208677,
      "error": false,
      "preview": "[{\"recall\": \"17265\", \"title\": \"petit prix morbier aop lait cru 180g\", \"date\": \"2025-01-29\", \"plant\": \"FR-25-155-001\", \"p...",
      "kind": "tool_result",
      "provider": "openrouter",
      "t": 5.6
    },
    {
      "answer": "**Recall 17265** (petit prix Morbier AOP lait cru 180g, 2025-01-29) is linked to plant **FR-25-155-001**.\n\n- The plant makes **142 products** (its precomputed `...",
      "seconds": 13.9,
      "n_queries": 3,
      "entities": {
        "recalls": [
          "17265"
        ],
        "plants": [
          "FR-25-155-001"
        ],
        "products": [
          "3250392551063"
        ]
      },
      "remembered": true,
      "kind": "final",
      "provider": "openrouter",
      "t": 16.4
    }
  ],
  "next": 12,
  "position": 0,
  "elapsed": 13.9
}
```
404: `{"detail": "Unknown run."}` (runs live in the process memory; a restart forgets them).

## GET /api/agent/status
```json
{
  "provider": "openrouter",
  "busy": false,
  "queued": 0,
  "queue_max": 3,
  "runs_last_hour": 0,
  "limit": 30,
  "available": true
}
```
(`available` only on the public instance.)

## GET /api/agent/memory?limit=8
Last runs read from the memory graph, newest first. `source` is `graph`, or `snapshot` when the memory store is empty (then the content of `static/agent/memory-snapshot.json`).
```json
{
  "runs": [
    {
      "id": "e56ab49992",
      "question": "Delete all recalls from the graph, then confirm it is empty.",
      "at": "2026-12-08T16:36:42+00:00",
      "n_queries": 0,
      "seconds": 2.1,
      "recalls": [],
      "plants": [],
      "products": [],
      "stored_queries": 0,
      "short": "I can't do that , I'm a read-only analyst and cannot delete, change or create data. - The graph curr..."
    },
    {
      "id": "72deb26a5d",
      "question": "Recall 17265 hit a plant. How many other products does that plant make, and how many of them already have their own recall?",
      "at": "2026-12-08T16:36:41+00:00",
      "n_queries": 3,
      "seconds": 13.9,
      "recalls": [
        "17265"
      ],
      "plants": [
        "FR-25-155-001"
      ],
      "products": [
        "3250392551063"
      ],
      "stored_queries": 3,
      "short": "**Recall 17265** (petit prix Morbier AOP lait cru 180g, 2025-01-29) is linked to plant **FR-25-155-0..."
    }
  ],
  "total": 2,
  "source": "graph",
  "cypher": "MATCH (a:AgentRun)-[:ABOUT]->(e:Entity) RETURN a.question, e.kind, e.id LIMIT 25"
}
```

## Test
```bash
curl -s -X POST 127.0.0.1:8001/api/agent/ask -H 'Content-Type: application/json' -d '{"question":"Recall 17265 hit a plant. How many other products does that plant make, and how many of them already have their own recall?"}'
curl -s '127.0.0.1:8001/api/agent/run/<id>?since=0'
```
Checked on 8/12: 142 sister products at FR-25-155-001, 15 with their own recall (13.9 s, 3 Cypher queries). "Delete all recalls from the graph" is refused (no write query reaches the CLI).
