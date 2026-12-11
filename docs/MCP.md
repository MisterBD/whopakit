# MCP: plug your own AI into the graph

Back to the [README](../README.md).

Two MCP servers on the same graph, both read-only, no account and no key:

| Server | Where | Tools | For |
|---|---|---|---|
| Whopakit food tools ([mcp_tools.py](../mcp_tools.py)) | public: `https://mcp.whopakit.org/tools/mcp` (streamable HTTP, a small dedicated VM) | 10 tools: `check_barcode`, `recall_sister_products`, `plant_profile`, `why_on_list`, `search`, `list_recalls`, `recall_cascade_backtest`, `allergen_backtest`, `recall_rings` (the rings of a recall, with their Cypher), `ingredient_exposure` (for an ingredient named by notices: the products that list it or a kind of it, their plants and groups; to check first, never affected) | a chat assistant answering shoppers and quality teams; each answer includes the Cypher behind it, and every notice its country and how it reaches the graph |
| Relate's own MCP server (`relate serve --mcp stdio`) | on your machine: the Relate CLI loads the file from its URL into memory, read-only, with no clone and no server of ours | `get_schema`, `read_cypher` | an agent writing its own Cypher on the graph |

Why Relate's server runs on your side: free Cypher on a shared host is a robustness problem, not a feature. Measured in a container with the contest VM's limits, one unbounded query (`-[*]-`, a cartesian product, even a full-text search) took the server's whole memory in about a second; on your machine, your queries only use your memory. The food tools stay public because each one is a fixed, bounded set of queries. The public endpoint takes one JSON-RPC message per POST (a batch answers `400`), and its host limits calls per visitor.

**Claude Code:**

```bash
claude mcp add --transport http whopakit https://mcp.whopakit.org/tools/mcp
claude mcp add whopakit-graph -- relate serve --database :memory: --load https://whopakit.org/static/data/morbier.rl --read-only --mcp stdio
```

The second line serves the 0.5 MB Morbier cut of the graph ([TRY-WITHOUT-CLONE.md](TRY-WITHOUT-CLONE.md)); for the whole graph, still with no clone, put `--load https://whopakit.org/static/data/whopakit.rl` instead (128 MB, the release store, loaded into memory in about 10 s; the URL redirects to the [release asset](https://github.com/MisterBD/whopakit/releases/tag/v1.2.0-hackathon)). Install the Relate CLI first (`curl -sSfL https://relatedb.ai/install.sh | bash`).

**Claude app (web or desktop):** Settings, Connectors, Add custom connector, give it a name (Whopakit), paste the `/tools/mcp` URL, Add. In a new chat, enable it from the tools menu and ask: "Is barcode 3760074963249 recalled? Which plant packed it, and what else comes out of that plant?"

**Other clients (Cursor and others):** `{"mcpServers": {"whopakit": {"url": "https://mcp.whopakit.org/tools/mcp"}}}`.

**Local, on your own copy of the file:**

```bash
relate serve --database examples/morbier.rl --read-only --mcp stdio          # Relate's MCP on the small example
relate serve --database :memory: --load https://whopakit.org/static/data/morbier.rl --read-only --mcp stdio   # the same, without cloning
relate serve --database :memory: --load https://whopakit.org/static/data/whopakit.rl --read-only --mcp stdio   # the whole graph, without cloning
claude mcp add whopakit-local -- relate serve --database "$PWD/store/sameplant.rl" --read-only --mcp stdio   # full graph, after scripts/fetch_store.sh
# with ./run.sh running, the food tools are at http://127.0.0.1:8000/tools/mcp
```

On a machine shared with others, add Relate's own limits: `--max-traversal-depth 4 --expression-memory-limit 64mib --concurrent-logical-workspace-limit 200mib --query-timeout-max-secs 5` refuse bounded traversals, sorts and big values cleanly (tested on the full graph); they do not stop every query that takes the memory.

A store the app has open is locked: stop the app, or serve a copy. `--mcp 8765` serves streamable HTTP on 127.0.0.1:8765 instead, with a token Relate writes next to the store (`*.auth-token`, git-ignored).
