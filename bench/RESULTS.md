# Graph tools vs web search: a measured benchmark

Whopakit links EU food products to the plant that made them (the oval health mark printed on the pack), to official
French recalls (RappelConso), to their sister products, allergens, Nutri-Score, NOVA, Green-Score and additives, in one
Relate file. This benchmark asks one question: does an AI answer food questions better with our graph tools than with
web search?

Same model, same 25 questions, two arms, graded automatically and strictly against the graph. Run on 2026-12-09.

## Headline

| Model | Arm | Right | List and count questions | Single facts | Mean F1 | "Don't know" | Confident wrong | Cost per question | Median latency |
|---|---|---|---|---|---|---|---|---|---|
| GPT-6.2 Sol | graph tools (MCP) | **24/25** | **11/12** | 13/13 | 0.96 | 0 | 1 | 0.012 USD | 4.3 s |
| GPT-6.2 Sol | web search | 13/25 | 2/12 | 11/13 | 0.62 | 7 | 5 | 0.042 USD | 13.9 s |
| Claude Sonnet 5.5 (6 questions) | graph tools (MCP) | 6/6 | 6/6 | not run | 1.00 | 0 | 0 | 0.045 USD | 7.3 s |
| Claude Sonnet 5.5 (6 questions) | web search | 2/6 | 2/6 | not run | 0.42 | 2 | 2 | 0.072 USD | 14.8 s |

**GPT-6.2 Sol with our graph tools got 11 of 12 list and count answers right; with web search, 2 of 12.**

How to read it:

- On single facts that sit on one public page (a recall date, a Nutri-Score, the company behind a health mark, the
  town of a plant), web search does well: 11 of 13. The graph is not needed to look up one fact.
- On questions that need a join or an aggregate across sources (how many products come from the plant named in a
  recall, which of them were recalled later, which are sold in Germany, which list the allergen of the recall), web
  search mostly says "I don't know" or returns a partial list. These are the questions a quality team or a journalist
  actually needs, and they are where the graph answers in one tool call.
- The graph arm was also 3 times cheaper and 3 times faster per question, because one tool call replaces 5 searches.
- The graph is not the world. The audit below lists the places where the web found real facts the graph misses, and
  one question (Q20) where the graph's own data is incomplete. Read it before quoting the score.

> **Update after this run (9 Dec, afternoon).** The audit of Q20 found a real bug: the Open Food Facts export often leaves the `allergens` tag column empty while `allergens_en` is filled. `build.py` now reads both (traces excluded). Allergen data went from 21% to 49% of products, and the 3 Labeyrie products the web arm cited now carry milk in the graph. The scores above are those of the run, on the graph as it was then; rerun with `python3 run.py --force` to score against the current graph.

## Setup

**Model.** `openai/gpt-6.2-sol` through OpenRouter, provider default settings (no temperature, no reasoning effort
set), identical in both arms. A repeat with `anthropic/claude-sonnet-5.5` was planned if the budget allowed; it
allowed six questions, so Sonnet ran both arms on the first six list-and-count questions in id order (Q02, Q07,
Q16, Q17, Q18, Q19). It is a cross-model check, not a full score.

**Graph arm (A).** The model gets 8 function tools, read live from `tools/list` of the two public MCP servers and
called over HTTPS (stateless JSON-RPC, `tools/call`):

- the 6 Whopakit food tools at `/tools/mcp`: `check_barcode`, `recall_sister_products`, `plant_profile`,
  `why_on_list`, `search`, `allergen_backtest`;
- Relate's own MCP at `/mcp`: `get_schema` and `read_cypher` (read-only, every read needs a `LIMIT` or an aggregate,
  5 s timeout).

At most 8 tool turns per question (parallel calls in one turn count as one turn); after the 8th the model is forced
to answer. No question came close: GPT used at most 4 turns (1.96 tool calls on average), Sonnet at most 5. Tool
results go back as returned, cut at 12,000 characters; for `read_cypher` only `columns`, `rows` and `error` are kept
(the query plan is dropped). The MCP server's own `instructions` text is not injected: the model sees only the tool
names, descriptions and schemas.

**Web arm (B).** The same model with OpenRouter's `openrouter:web_search` server tool (the current replacement for the
`:online` suffix and the web plugin), and none of our tools. Settings: engine Exa, 5 results per search, 2,000
characters per result, `max_uses` 5, and our own published material excluded (`github.com`, `githubusercontent.com`,
`same-plant.vercel.app`, `devpost.com`, `scw.cloud`). Exa, because OpenAI's native search ignores `excluded_domains`.
The exclusion, because of the contamination found in the pilot (see Caveats). Third-party sites stay allowed,
including `touslesrappels.fr` (recalls listed per health mark) and `sameplant.com` (an unrelated US site about store
brands).

**Prompts (verbatim).** System, graph arm: "You answer questions about food products, the plants that make them and
official food recalls. Use the tools you are given. Answer only from what the tools return; if the tools cannot tell,
say you don't know." System, web arm: the same first sentence, then "Use web search. Answer only from what you find; if
you cannot find it, say you don't know." User message: the question, then "End your reply with a JSON block on its own
line: {"answer": <ANSWER>} where <ANSWER> is <format>. If you don't know, use {"answer": null}." The format depends on
the answer type (for example "a JSON list of barcodes as strings").

**Data.** Store build v7 of 2026-12-09: 160,710 products, 18,959 plants, 5,573 recalls. The 25 ground-truth queries
give identical answers on a local copy of the store and on the live public endpoint (`python3 questions.py --live`).

## Grading

Automatic and strict (`grade.py`). The last `{"answer": ...}` block of the reply is parsed; no block or `null`
counts as "don't know", which is wrong but reported apart from confident wrong answers.

- yes/no, counts, NOVA, Nutri-Score: exact match after normalisation ("Nutri-Score D" is d, "12" is 12).
- Dates: same calendar day (ISO, DD/MM/YYYY and "29 January 2025" styles are parsed).
- Plant codes: same code once spaces, dots, dashes and the EU suffix (CE, EC, UE...) are removed.
- Names: the normalised answer contains the official value or a listed alias (accents, case, punctuation ignored).
  Aliases: "Jean Perrin" for SA Perrin Vermot (its trade name at Cléron), "Yoplait" for Yoplait Production France,
  "Foodiz" for Foodiz Fresh.
- Lists: set comparison. A list is right only with precision 1.0 and recall 1.0; partial F1 is reported. Barcodes
  compare as digits without leading zeros, notice numbers as digits, additives as E-numbers.

One rule was widened after the first answers came in: both arms answered Q14 with "FR 41 059 003 UE", the mark as
printed on the notice ("UE" is the French form of "EC"), so the plant-code rule now drops "UE" too. It applies to both
arms and changes no other answer.

## The 25 questions and their ground truth

Each answer is computed from the graph by the Cypher query stored with the question (`questions.py`,
`ground_truth.json`). "Sister products" of a recall are, as in the app, the products whose Open Food Facts record
carries the health mark of a plant the notice names, minus the product(s) the notice itself recalls.

| # | Who asks | Question | Ground truth |
|---|---|---|---|
| Q01 | shopper | I have a Morbier cheese with barcode 3760074963249. Has this exact product (this barcode) been the subject of an official French product recall notice (RappelConso)? | yes |
| Q02 | shopper | Which RappelConso recall notice numbers cover the Morbier cheese with barcode 3760074963249? List every notice number. | 17473, 17495 |
| Q03 | shopper | Is there an official French recall notice (RappelConso) for Lidl's cheese 'Mont du Massif Jurassien', barcode 4056489515876? | no |
| Q04 | shopper | Has E.Leclerc's Eco+ crème fraîche épaisse 15% (barcode 3450970060455) ever been the subject of an official French recall notice (RappelConso)? | no |
| Q05 | shopper | What is the Nutri-Score of the Morbier cheese with barcode 3760074963249? | d |
| Q06 | shopper | What NOVA group (1 to 4) is Yoplait Skyr nature 0%, barcode 3329770077003? | 1 |
| Q07 | shopper | Which additives in Panzani 'Le Ravioli Carbonara' (barcode 3261052884407) are rated high risk (the highest health-concern tier)? Give their E-numbers. | E171, E250 |
| Q08 | shopper | Which plant made the Morbier cheese with barcode 3760074963249? Give the plant's EU health-mark (oval stamp) code. | FR-25-155-001 |
| Q09 | journalist | Lidl's cheese 'Mont du Massif Jurassien' (barcode 4056489515876) is a store brand. Which company's plant actually makes it? Give the company name. | SA PERRIN VERMOT |
| Q10 | journalist | E.Leclerc's Eco+ crème fraîche épaisse 15% (barcode 3450970060455) is a store brand. Which company's plant actually makes it? Give the company name. | YOPLAIT PRODUCTION FRANCE |
| Q11 | shopper | In which town is the plant that makes REWE ja! Hähnchen Schnitzel (barcode 4337256240260)? | Rheda-Wiedenbrück |
| Q12 | shopper | Do the Morbier cheese with barcode 3760074963249 and Lidl's 'Mont du Massif Jurassien' with barcode 4056489515876 come out of the same plant? | yes |
| Q13 | quality team | On what date was RappelConso recall notice 17265 (Petit Prix Morbier AOP raw milk 180 g) published? | 2025-01-29 |
| Q14 | quality team | RappelConso recall notice 23907 (Carrefour Le Marché salmon teriyaki onigiri) identifies the plant by its health mark. What is that plant's health-mark code? | FR-41-059-003 |
| Q15 | quality team | Which company operates the plant named on RappelConso recall notice 23907 (Carrefour Le Marché salmon teriyaki onigiri)? Give the company name. | FOODIZ FRESH |
| Q16 | quality team | RappelConso recall notice 17265 (Petit Prix Morbier) names a plant by its health mark. How many other products (distinct barcodes listed in Open Food Facts) come from that same plant, not counting the product the notice recalls? | 142 |
| Q17 | quality team | Among the products made at the plant named on RappelConso recall notice 17265 (other than the product that notice recalls), how many had already been the subject of their own RappelConso notice on or before the date of notice 17265? | 7 |
| Q18 | quality team | Among the products made at the plant named on RappelConso recall notice 17265 (other than the product that notice recalls), which ones were recalled only later: they have RappelConso notices of their own, all published after notice 17265? List their barcodes. | 3324440440361, 3324440456362, 3324440456669, 3324440459257, 3324440493008, 3350030178024, 3596710333288, 3760074963249 |
| Q19 | quality team | RappelConso recall notice 17265 (Petit Prix Morbier) names a plant. Which products from that plant, other than the product the notice recalls, are sold in Germany? List their barcodes. | 20068073, 3760074963249, 4056489515876 |
| Q20 | quality team | RappelConso notice 8761 (Blini tarama saumon offre découverte) was a recall for undeclared milk. Which other products made at the same plant list milk among their allergens (as an ingredient, not just 'may contain' traces)? List their barcodes. | 3292070008186, 3292070008254, 3292070008308 (see audit) |
| Q21 | quality team | Which other RappelConso recall notices name the same plant as recall notice 23907 (Carrefour Le Marché salmon teriyaki onigiri)? List the notice numbers. | 22341 |
| Q22 | quality team | How many products (distinct barcodes listed in Open Food Facts) come from the plant named on RappelConso recall notice 23907, not counting the product the notice recalls? | 45 |
| Q23 | journalist | How many RappelConso recall notices name the plant with health mark FR 25.155.001 CE? | 29 |
| Q24 | journalist | Which brands have products made at the plant with health mark FR 17.421.007 CE? List the brand names. | Larnaudie, Maison Peneau, Petit Navire |
| Q25 | journalist | Which products made at the plant with health mark FR 72.181.001 CE are sold in Germany? List their barcodes. | 3329770065482, 3329770077003, 3450970060455 |

Mix: 4 yes/no (2 recalled, 2 clean), 8 lists, 4 counts, 2 plant codes, 3 company names, 1 town, 1 date, 2 scores.
The 12 "list and count" questions are the 8 lists and the 4 counts.

## Per-question results

| # | Kind | GPT-6.2 Sol graph | GPT-6.2 Sol web | Sonnet 5.5 graph | Sonnet 5.5 web |
|---|---|---|---|---|---|
| Q01 | barcode recall status (recalled) | right | right | not run | not run |
| Q02 | recall notices of a barcode | right | wrong, F1 0.67 (17495) | right | right |
| Q03 | barcode recall status (clean) | right | don't know | not run | not run |
| Q04 | barcode recall status (clean) | right | don't know | not run | not run |
| Q05 | Nutri-Score of a product | right | right | not run | not run |
| Q06 | NOVA group of a product | right | right | not run | not run |
| Q07 | additives rated high risk in a product | right | wrong, F1 0.67 (E171, E250, E339, E452) | right | right |
| Q08 | plant behind a barcode (code) | right | right | not run | not run |
| Q09 | company behind a store brand | right | right | not run | not run |
| Q10 | company behind a store brand | right | right | not run | not run |
| Q11 | town of the plant behind a barcode | right | right | not run | not run |
| Q12 | same plant, two barcodes | right | right | not run | not run |
| Q13 | date of a recall | right | right | not run | not run |
| Q14 | plant named on a recall (code) | right | right | not run | not run |
| Q15 | company behind a recall | right | right | not run | not run |
| Q16 | sister products count for a recall | right | don't know | right | don't know |
| Q17 | sister products already recalled | right | don't know | right | don't know |
| Q18 | sister products recalled later | right | don't know | right | wrong, F1 0.00 (3263856419212) |
| Q19 | sister products sold in Germany | right | wrong, F1 0.40 (3760074963249, 4007835100079) | right | wrong, F1 0.50 (3760074963249) |
| Q20 | sister products of an allergen recall that contain the allergen | right | wrong, F1 0.00 (3292070005314, 3292070004775, 3292070009473) | not run | not run |
| Q21 | other recalls at the same plant | right | right | not run | not run |
| Q22 | sister products count for a recall | wrong (44) | don't know | not run | not run |
| Q23 | recall count of a plant | right | don't know | not run | not run |
| Q24 | brands out of one plant | right | right | not run | not run |
| Q25 | products of a plant sold in Germany | right | wrong, F1 0.80 (3329770077003, 3450970060455) | not run | not run |

## Three telling examples

**1. Q18, "which sister products of recall 17265 were recalled only later?" (8 barcodes).** The graph arm made one
call, `recall_sister_products(recall_id="17265")`, whose answer splits the 142 sister products into recalled before (7),
recalled later (8) and never recalled (127); it returned the 8 barcodes in 3.6 s for 0.01 USD. The web arm ran 9
searches, found notice 17265 and the later notice 17473, then stopped: "appearing in that later notice isn't enough:
for example, 3250391160785 also appears in notice 17263", answer null (20.9 s, 0.06 USD). The web can read each notice;
it cannot hold the dates of every notice of every product of a plant at once. Sonnet on the web found one real later
recall (see audit) and said its search limit ran out before it could get the rest.

**2. Q23, "how many recall notices name the plant FR 25.155.001 CE?" (29).** The graph arm: one `plant_profile`
call, 29, in 3.4 s. The web arm: 8 searches, "I found several RappelConso notices that cite FR 25.155.001 CE, including
a Morbier recall and a Raclette recall, but I couldn't verify a complete count", answer null. Rerun with twice the
search budget (10 searches allowed, 14 reported, 0.11 USD): it found 10 notices and still did not commit to a number.
The graph joins the health mark printed on each notice to the plant, so the count is one lookup.

**3. Q16, "how many other products come from the plant named in recall 17265?" (142), and what the web actually knows.**
Graph arm: one call, 142. Web arm with our pages excluded: "I found at least six other distinct barcodes with that
mark in Open Food Facts, but I couldn't verify the full count", null (also null with 10 searches). In the pilot, with
OpenAI's native search and no exclusion, the same model answered 142 and explained: "The Same Plant project's Open
Food Facts analysis found 142 distinct barcodes linked to that plant". It had found our own published write-up (our
README states the same numbers). The open web knows
this number only because we published it from the graph; that is why our domains are excluded from the web arm
(pilot transcript kept in `pilot/native-web-no-exclusion/`).

## Audit: where the graph is not the world

Every answer graded wrong was checked by hand on the day of the run, against live Open Food Facts records and the
GTIN lists of the notices.

- **Q20 (allergen recall 8761): the graph's ground truth is incomplete.** The web arm listed 3292070005314 (Ktipiti),
  3292070004775 (Tarama) and 3292070009473 (L'atelier blini). On live Open Food Facts all three list milk among their
  allergens and carry the mark FR 14.712.042 CE. The graph has no allergens for them: the build reads the `allergens`
  column of the Open Food Facts export, which was empty for these three products in the export used, while their live
  records list milk. Against live Open Food Facts the full answer has at least 6 barcodes, and
  both arms would be partial (3 of 6 each). Scored that way, the GPT graph arm falls to 23/25; the web arm stays at
  13/25.
- **Q18 (Sonnet, web): a real later recall outside the graph.** 3263856419212 is Franprix Morbier au lait cru 250 g,
  recalled by notice 17489 on 2025-02-20, a notice that prints FR 25.155.001 CE. The graph links notice 17489 to the
  plant, but the product's Open Food Facts record has no health mark, so it is not counted among the plant's sister
  products. In the real world it plausibly belongs in the answer; the strict grade counts it wrong, and the graph arm's
  8-barcode answer would be incomplete by the same measure.
- **Q19 (GPT, web):** 4007835100079 is "Morbier, Fromagerie Perrin Vermot", sold in France and Germany according to
  Open Food Facts, but its record has no health mark. Plausible, not verifiable by the mark.
- **Q02 and Q25: ground truth confirmed.** Notice 17473 lists barcode 3760074963249 among its GTINs (the web arm
  found only 17495); 3329770065482 (Perle de lait au citron) carries FR 72.181.001 CE and is sold in Germany on live
  Open Food Facts (the web arm missed it).
- **Q07:** the web arm added E339 and E452 (phosphates), which our EFSA-based rating classes as moderate, not high.
  The question depends on our rating scale, which the web cannot see; Sonnet's web arm still got it right.
- **Q03 and Q04 (clean barcodes):** the web arm said "I don't know" rather than "no": it cannot prove an absence. The
  graph's "no" means "no notice names this barcode in the sources used", which is also what the tool says.
- **Q22 (the graph arm's only miss):** the notice recalls GTIN 3523680535589, which is not in Open Food Facts. The
  plant also makes 3523680507999 "Onigiri saumon teriyaki" (Carrefour), same name and brand under another barcode,
  and the model excluded it too: 44 instead of 45. A wording ambiguity in our question more than a wrong reading.

## Caveats

- **By construction**, web search cannot see our joined data: the plant behind a barcode, the dates of every notice of
  every product of that plant, its sales countries. This benchmark measures what connected context adds to the same
  model; it does not say the web is bad. On single facts the web did well.
- **Ground truth is the graph**, a snapshot of Open Food Facts and RappelConso. Products whose Open Food Facts record
  has no health mark are outside it, and some allergen data is stale (audit above). Newer notices or product updates
  after the build are not in it.
- **Question selection is ours.** We wrote the 25 questions, starting from the ids we showcase (recall 17265, recall
  23907, plants FR 25.155.001 CE and FR 72.181.001 CE) and others found by query. 12 of 25 need a join or an aggregate,
  which is where a graph should help. They are not a random sample of user questions, and the graph arm's tools were
  designed for this kind of question.
- **Search cap.** The web arm had at most 5 searches per question (budget), the graph arm up to 8 tool turns (it used
  at most 5). OpenRouter's reported search counts averaged 4.9 (GPT) and 6.2 (Sonnet) per question: the reported
  count can exceed the cap. A sensitivity check reran Q16 and Q23 with a cap of 10: both stayed "don't
  know". Sonnet's web arm said several times that its search limit ran out.
- **One run, no repeats.** No variance estimate; provider default sampling. Sonnet ran 6 questions only.
- **Contamination.** Our public README states the 17265 numbers (142 sister products, 7 before, 8 later). Without
  domain exclusion, the web arm quoted them (example 3). Our own domains are excluded in the scored run; any copy of our
  numbers elsewhere on the web would still count for the web arm.

## Cost and latency

| Model | Arm | Questions | Cost | Per question | Mean latency | Median latency | Tool calls or searches per question |
|---|---|---|---|---|---|---|---|
| GPT-6.2 Sol | graph | 25 | 0.304 USD | 0.012 USD | 5.1 s | 4.3 s | 1.96 tool calls |
| GPT-6.2 Sol | web | 25 | 1.040 USD | 0.042 USD | 12.6 s | 13.9 s | 4.92 searches |
| Claude Sonnet 5.5 | graph | 6 | 0.270 USD | 0.045 USD | 7.5 s | 7.3 s | 3.00 tool calls |
| Claude Sonnet 5.5 | web | 6 | 0.434 USD | 0.072 USD | 15.1 s | 14.8 s | 6.17 searches |

Costs are OpenRouter's `usage.cost` for every call, including search fees. Latency is wall time per question,
including the MCP round trips to the VM. Total logged spend: 2.79 USD (scored runs 2.05, pilots and web engine tests
0.53, sensitivity check 0.22), all in `costlog.jsonl`.

## Files

- `questions.py`: the 25 questions with their Cypher and frozen answers; recomputes the ground truth.
- `gtdb.py`: read-only access to a local copy of the store (for `questions.py --local`).
- `ground_truth.json`: questions, Cypher, answers, accepted aliases, answer formats.
- `run.py`: both arms (stdlib only), budget guard, transcripts.
- `grade.py`: strict grading, writes `results.json`, prints the tables.
- `results.json`: every graded answer (given, expected, precision, recall, F1, cost, latency, tool calls).
- `runs/<model>/<arm>/<question>.json`: full transcripts (messages, tool calls and the results as sent; web citations).
- `costlog.jsonl`: one line per OpenRouter call (tokens, cost, searches, seconds).
- `pilot/native-web-no-exclusion/`: the contaminated pilot (native search, no exclusion).
- `sensitivity-cap10/`: Q16 and Q23 with a 10-search cap.

## How to rerun

From this folder, with an OpenRouter key in `OPENROUTER_API_KEY`:

```
python3 run.py --force
```

This reruns GPT-6.2 Sol on all 25 questions in both arms and grades (about 1.35 USD at today's prices; the run stops
by itself before the logged spend passes `BENCH_BUDGET_USD`, default 3.00, so raise it or clear `costlog.jsonl` for a
fresh budget). Without `--force`, existing transcripts are kept and only missing answers run. The Sonnet check:
`python3 run.py --model anthropic/claude-sonnet-5.5 --only Q02,Q07,Q16,Q17,Q18,Q19 --force`. Grading alone:
`python3 grade.py`. Ground truth on the public read-only endpoint, no store needed: `python3 questions.py --live`
(add `--write` to refresh `ground_truth.json`).

Data: Open Food Facts (ODbL), RappelConso (Licence Ouverte 2.0).
