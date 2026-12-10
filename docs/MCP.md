# MCP: plug your own AI into the graph

Back to the [README](../README.md).

Two public endpoints, read-only, no account and no key (streamable HTTP), served from a small dedicated VM:

| Endpoint | Server | Tools | For |
|---|---|---|---|
| `https://mcp.whopakit.org/tools/mcp` | Whopakit food tools ([mcp_tools.py](../mcp_tools.py)) | 10 tools: `check_barcode`, `recall_sister_products`, `plant_profile`, `why_on_list`, `search`, `list_recalls`, `recall_cascade_backtest`, `allergen_backtest`, `recall_rings` (the rings of a recall, with their Cypher), `ingredient_exposure` (for an ingredient named by notices: the products that list it or a kind of it, their plants and groups; to check first, never affected) | a chat assistant answering shoppers and quality teams; each answer includes the Cypher behind it, and every notice its country and how it reaches the graph |
| `https://mcp.whopakit.org/mcp` | Relate's own MCP server (`relate serve --read-only --safe`) | `get_schema`, `read_cypher` | an agent writing its own Cypher on the full graph (every read needs a `LIMIT` or an aggregate) |

**Claude Code:**

```bash
claude mcp add --transport http whopakit https://mcp.whopakit.org/tools/mcp
claude mcp add --transport http whopakit-graph https://mcp.whopakit.org/mcp
```

**Claude app (web or desktop):** Settings, Connectors, Add custom connector, give it a name (Whopakit), paste the `/tools/mcp` URL, Add. In a new chat, enable it from the tools menu and ask: "Is barcode 3760074963249 recalled? Which plant packed it, and what else comes out of that plant?"

**Other clients (Cursor and others):** `{"mcpServers": {"whopakit": {"url": "https://mcp.whopakit.org/tools/mcp"}}}`.

**Local, on your own copy of the file:**

```bash
relate serve --database examples/morbier.rl --read-only --mcp stdio          # Relate's MCP on the small example
relate serve --database :memory: --load https://whopakit.org/static/data/morbier.rl --read-only --mcp stdio   # the same, without cloning
claude mcp add whopakit-local -- relate serve --database :memory: --load https://whopakit.org/static/data/morbier.rl --read-only --mcp stdio
claude mcp add whopakit-local -- relate serve --database "$PWD/store/sameplant.rl" --read-only --mcp stdio
# with ./run.sh running, the food tools are at http://127.0.0.1:8000/tools/mcp
```

A store the app has open is locked: stop the app, or serve a copy. `--mcp 8765` serves streamable HTTP on 127.0.0.1:8765 instead, with a token Relate writes next to the store (`*.auth-token`, git-ignored).
