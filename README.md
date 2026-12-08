<p align="center">
  <a href="https://same-plant.vercel.app">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
      <img src="docs/logo.svg" alt="Same Plant" width="300">
    </picture>
  </a>
</p>

<p align="center"><b>A food recall names one product. The plant behind it may make a hundred others.<br>Same Plant shows you which ones.</b></p>

<p align="center">
  <img alt="Relate 1.5.0" src="https://img.shields.io/badge/Relate-1.5.0-4C7DFF">
  <img alt="Neo4j hackathon" src="https://img.shields.io/badge/Neo4j-hackathon-018BFF">
  <img alt="Open data" src="https://img.shields.io/badge/data-open-19E3C1">
  <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-FF2D78">
</p>

<h3 align="center">Live demo: <a href="https://same-plant.vercel.app">https://same-plant.vercel.app</a></h3>
<p align="center"><sub>Static snapshot of the app. Run it locally for live Relate queries and the live agent.</sub></p>

---

## TL;DR

- Every animal-origin food sold in the EU carries a small oval mark that identifies the plant it came from (for example `FR 25.155.001 CE`). One plant often packs for many brands, supermarket own labels and countries.
- Same Plant links **160,710 Open Food Facts products** to **18,959 plants**, and **5,573 official French recalls** (RappelConso) to both, in a single **Relate** file (Neo4j's embedded graph database): about 226,000 nodes and 549,000 relationships.
- Pick a recall, and you get its **sister products**: same plant, other brands, other countries. Those that already have their own recall show up in red. The rest are the ones to check first.
- **Same plant does not mean affected.** It means "look here next".

<p align="center">
  <img src="docs/demo.gif" alt="Replay of a real recall cascade: the plant FR 79.299.001 sits in the middle of its brand families, and from 9 to 21 September 2022 the recalled brands turn red one by one, then the Galaxy view shows the plants shared by big brands and supermarket labels." width="900">
</p>
<p align="center"><sub>A real cascade, replayed: plant FR 79.299.001, September 2022, 21 notices, 14 brands in 12 days. Then the Galaxy.</sub></p>

<table>
  <tr>
    <td width="33%"><img src="docs/recall-check.png" alt="Recall check for a Morbier cheese recalled on 29 January 2025: 1 product in this recall, 15 sister products already recalled by their own notice, 127 to check."></td>
    <td width="33%"><img src="docs/who-makes-it.png" alt="Who really makes it: EU approved plants ranked by how many brand families and countries they supply."></td>
    <td width="33%"><img src="docs/galaxy.png" alt="Galaxy view focused on Nestle: 421 plants make products for both a big brand and a supermarket own label, sold in 76 countries."></td>
  </tr>
  <tr>
    <td align="center"><sub>Recall check</sub></td>
    <td align="center"><sub>Who really makes it?</sub></td>
    <td align="center"><sub>Galaxy</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%"><img src="docs/agent.png" alt="Ask the agent: a recorded run on recall 17265, with each Cypher query the agent wrote, its row count and run time, the answer citing recall ids, plant codes and barcodes, and the agent memory read back from the graph."></td>
    <td width="50%"><img src="docs/deck.png" alt="First slide of the pitch deck: Same Plant, every recall has sister products, open European food data in one Relate graph."></td>
  </tr>
  <tr>
    <td align="center"><sub>Ask the agent (replay of a real run)</sub></td>
    <td align="center"><sub>Pitch deck</sub></td>
  </tr>
</table>

## Why this exists

<img src="docs/hero-800.webp" alt="A wedge of farmhouse cheese on a wooden board next to a card printed with an oval mark reading a fictional plant code." width="360" align="right">

On 29 January 2025, a Petit Prix Morbier cheese was recalled in France. The notice names one product, one barcode, one brand.

The notice also gives the oval mark from the pack: plant `FR 25.155.001`. Follow that code into Open Food Facts and it leads to **142 sister products** under other brands and labels. **15 of them** were already recalled by their own notice. The other 127? The notice does not mention them, and that is not its job. The link is printed on every pack, just never in words.

So the people who have to ask "what else should I check?" (quality teams at retailers and brands, food safety inspectors, journalists, curious shoppers) end up doing it by hand, one barcode at a time.

I built Same Plant in an afternoon at the **AI Tinkerers × Neo4j hackathon in Paris (8 December 2026)** to turn that question into a two or three hop graph query. It is also my entry for the **Relate by Neo4j Hackathon**.

<br clear="right">

## What you can do with it

<img src="docs/plant-800.webp" alt="A countryside dairy among green meadows with white vans leaving in several directions." width="360" align="right">

- **Recall check.** Start from a real recall. See every sister product from the same plant: red when it already has its own official notice (with the link), grey when it is "to check". The Morbier case gives 142 sister products, 15 already recalled.
- **Cascade replay.** Replay a real cascade day by day. Plant `FR 79.299.001`, September 2022: 21 notices, 14 brands, 12 days. Press Play and watch the brands go red around the plant.
- **Who really makes it?** Plants ranked by how many brand families and countries they supply. Spoiler: big brands and supermarket own labels often come out of the same door.
- **Galaxy.** A WebGL map of the most connected European plants, brand families and countries, with brand logos in the bubbles. 421 plants make products for both a big brand and a supermarket own label, sold in 76 countries.
- **Ask the agent.** Ask the graph a question in plain language ("Recall 17265 hit a plant: which sister products are sold outside France?"). The agent reads the schema, writes its own Cypher, runs it, and answers with recall ids, plant codes and barcodes you can check. You watch every query go by, with its row count and run time. It comes in two flavours:
  - **Local**: Claude Code, headless, plugged into Relate's MCP server (`read_cypher`, `get_schema`) on a read-only copy of the store. Set `AGENT_PROVIDER=claude`.
  - **Public**: a small model through OpenRouter (DeepSeek by default) calling the Relate CLI in `--read-only` mode, behind hard limits (write queries refused before they run, 50 rows, 6 tool turns, 2 minutes and a run quota per hour). This is the default.

  In both, the model can only **read** the data, and the agent **remembers in a graph**: after each run, the backend (not the model) writes it back as `(:AgentRun)-[:RAN]->(:AgentQuery)` with `[:ABOUT]` links to the recalls, plants and products it cited (in the app store locally, in a small separate memory store for the public instance), and the next run starts by reading those notes. When no live agent is reachable, the page replays recorded runs. Details in [docs/AGENT-API.md](docs/AGENT-API.md).
- **Pitch deck.** The story in a few slides, at `/static/deck/index.html`.

The web app shows the exact Cypher sent to Relate for each view, and how long it took. No magic, just queries.

<br clear="right">

## How it uses Relate

- **Mode: single file** (`store/sameplant.rl`, built locally by `build.py`).
- **Why this mode**: the whole investigation context (products, plants, brands, countries, recalls) travels as one portable file that an app, a CLI or an AI agent can open in-process, with no database server, and query offline in milliseconds.
- **What the graph models**:

```
(:Product)-[:MADE_AT]->(:Plant)
(:Product)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(:BrandFamily)
(:Product)-[:SOLD_IN]->(:Country)
(:Recall)-[:RECALLS]->(:Product)      by barcode
(:Recall)-[:AT_PLANT]->(:Plant)       by health mark
```

About 226,000 nodes and 549,000 relationships.

Here is the real query behind **Recall check** (from `app.py`). Give it a recall id, it walks to the plant, then back out to every other product made there, and tells you which ones already have their own recall:

```cypher
MATCH (r:Recall {id: $id})-[:AT_PLANT]->(pl:Plant)<-[:MADE_AT]-(other:Product)
WHERE NOT EXISTS { MATCH (r)-[:RECALLS]->(other) }
OPTIONAL MATCH (other)<-[:RECALLS]-(r2:Recall)
WITH pl, other, collect(DISTINCT r2.id) AS own_recalls, collect(DISTINCT r2.url) AS own_urls
OPTIONAL MATCH (other)-[:HAS_BRAND]->(:Brand)-[:IN_FAMILY]->(f:BrandFamily)
WITH pl, other, own_recalls, own_urls, collect(DISTINCT f.name) AS brands
OPTIONAL MATCH (other)-[:SOLD_IN]->(c:Country)
WITH pl, other, own_recalls, own_urls, brands, collect(DISTINCT c.name) AS sold_in
RETURN pl.code AS plant, other.code AS code, other.name AS name, other.image AS image, brands, sold_in,
       own_recalls, own_urls
ORDER BY size(own_recalls) DESC, size(sold_in) DESC, CASE WHEN other.image = '' THEN 1 ELSE 0 END LIMIT 200
```

The same file can be served to an AI agent over MCP, read-only:

```bash
relate serve --database store/sameplant.rl --read-only --mcp stdio
```

It exposes two tools, `read_cypher` and `get_schema`. That is all the agent needs: the local agent uses exactly this, and the public one calls the same file through the Relate CLI in `--read-only` mode.

## Run it locally

Prerequisites: Python 3.10 or later.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export RELATE_TELEMETRY=0
python build.py            # builds store/sameplant.rl from data/extract/ (about 1 minute)
./run.sh                   # http://127.0.0.1:8000
```

The Galaxy view is at `http://127.0.0.1:8000/static/galaxy/index.html` (try `#focus=nestle`), the deck at `/static/deck/index.html`, the agent at `/static/agent/index.html`.

The agent needs the Relate CLI (`relate` on your `PATH`, or point `RELATE_BIN` at it) and, for the default mode, an OpenRouter key:

```bash
export RELATE_BIN=/path/to/relate               # default: relate
export OPENROUTER_API_KEY=...                   # or OPENROUTER_API_KEY_FILE=/path/to/key (chmod 600)
export OPENROUTER_MODEL=deepseek/deepseek-v4.1-flash   # default
./run.sh                                        # agent with OpenRouter

AGENT_PROVIDER=claude ./run.sh                  # agent with Claude Code + Relate MCP (CLAUDE_BIN, default: claude)

./run_public.sh                                 # public agent API only, http://127.0.0.1:8001/api/agent/
```

Without a key, the app still runs and the agent page replays recorded runs. Optional: `AGENT_CWD` (Claude Code working folder, a fresh temporary folder by default), `ALLOWED_ORIGINS` (CORS for the public API, empty by default). The full list is in [docs/AGENT-API.md](docs/AGENT-API.md).

## Where the data lives

- Inputs (committed): `data/extract/off-plants-extract-v2.tsv.gz` (Open Food Facts products with an EU plant code) and `data/extract/rappelconso.json.gz` (French official recall notices).
- Persistent store: `store/sameplant.rl`, created by `python build.py` (93 MB, not committed yet).
- Agent stores: `store/agent-ro.rl` and `store/agent-public-ro.rl`, read-only copies made from `store/sameplant.rl` on first start (delete them after a rebuild), and `store/agent-public-memory.rl`, the public agent's memory.

## Data and licences

See [DATA.md](DATA.md) for sources, extract sizes and how plant codes are normalised. In short: Open Food Facts (ODbL, product images CC BY-SA) and RappelConso (Licence Ouverte 2.0). Brand names appear as data only. Brand logos in the Galaxy come from Wikimedia Commons via Wikidata, displayed live and not copied into this repository; trademarks belong to their owners.

## Limits

I would rather you read this section than overclaim on my behalf.

- **Same plant does not mean affected.** A sister product shares the plant, not necessarily the line, the recipe or the batch. It is a list of things to check, not a list of things to throw away.
- **A plant code can be a repacking site**, not the original maker.
- **Open Food Facts is contributor data**, and the extract dates from December 2026, not from each recall date. A link in the graph today may not have existed on the day of a past recall.
- Only French recalls (RappelConso) for now, and only the notices that carry a health mark or a barcode can be linked.
- Always read the lot numbers and dates on each official notice.

## What's next

- A backtest on all past recalls: how often did the graph point at the next brand before its notice came out?
- One Relate file per recall investigation, including `relate pull` from a Neo4j database.
- A browser version on Relate WASM, so the online demo can run live queries too.
- UK FSA recalls.
- A recall-triage agent that asks a human before notifying anyone.

## AI usage

Built with AI coding agents (Claude Code with Claude Opus 5.5) directed by the author; the idea was reviewed by Claude Fable 5.2 and GPT-6.2 Astra. Data and numbers come from the open datasets above, computed by the code in this repository.

The two illustrations in this README (`docs/hero-800.webp`, `docs/plant-800.webp`) were generated with Gemini Nano Banana 2.1; they show no real brand, logo or plant number (the code on the oval card is fictional). The logo is a hand-drawn SVG. The colour palette is described in [docs/PALETTE-V4.md](docs/PALETTE-V4.md). The GIF and screenshots are captures of the app running on the real data; the product photo in the Recall check screenshot comes from Open Food Facts (CC BY-SA).

## Licence

Code: MIT (see [LICENSE](LICENSE)). Derived data: ODbL (see [DATA.md](DATA.md)).

---

<p align="center">
  Thanks to the thousands of <a href="https://world.openfoodfacts.org/">Open Food Facts</a> contributors who photograph labels nobody else reads,<br>
  to the <a href="https://rappel.conso.gouv.fr/">RappelConso</a> team for publishing recalls as open data,<br>
  and to the Neo4j and AI Tinkerers Paris teams for a very good afternoon.
</p>

<p align="center"><sub>Made in Paris by Dimitri Foucault, who works on cybersecurity and AI and hosts TsunamIA, a French-language podcast about AI.</sub></p>
