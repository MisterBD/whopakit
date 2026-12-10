# Sealed benchmark v10: graph API against web search

One question: does an AI answer food questions better with the Whopakit graph than with web search? This time the
key was sealed first. The 39 questions and their answers were computed on store v10, committed (commit `e9c08a0`)
and hashed **before any agent saw a question**, then each arm answered three times.

## Headline

- **With the graph API, Claude answered 38 of 39 questions right in each of the three passes.** The one miss is a
  104-barcode list, where it found 101 to 103.
- **With web search alone, about 2 in 3**: 26 of 39 in the full pass; on the 31 questions asked in all three passes,
  about 20 of 31, against 30 of 31 for the graph arm.
- **Joins and counts make the gap.** On lists and counts the graph arm got 18 of 19, every pass; the web arm 8 of 19 in
  the full pass, and 2 to 6 of 15 on the repeated subset. On single facts both arms are close: 20 of 20 and 18 of 20.
- **On the 14 questions about what v10 adds** (corporate groups, ingredients, the rings of a recall, the oval scope,
  European recalls), the graph arm got 14 of 14 three times. The web arm got most single facts (oval scope, recall dates,
  brand owner, contaminated raw material, plant behind a product recalled abroad) and none of the 9 ring counts nor the
  6 group-by-ingredient answers.
- The web arm is much stronger than in our v9 benchmark (19 of the 25 v9 questions, against 13 for GPT with web search
  then), because it queried the Open Food Facts API and RappelConso's open data API directly. Read the audit: several
  of its "wrong" answers are live data that our snapshot does not have, and five keys are debatable.

| Arm | Passes | Right (mean, SD over passes) | Lists and counts | Single facts | "Don't know" | Confident wrong |
|---|---|---|---|---|---|---|
| graph (all 39 questions) | 3 | **38 / 39 (97.4 %), SD 0** | 18 / 19 each pass | 20 / 20 each pass | 0 | 1 per pass (Q20, partial list) |
| web, full pass | 1 | 26 / 39 (66.7 %) | 8 / 19 | 18 / 20 | 5 | 8 |
| graph, the 31 repeated questions | 3 | 30 / 31 (96.8 %), SD 0 | 14 / 15 each pass | 16 / 16 each pass | 0 | 1 |
| web, the 31 repeated questions | 3 | 19.7 / 31 (63.4 %), SD 1.5 questions (4.9 points) | 4.3 / 15, SD 2.1 (6, 5, 2) | 15.3 / 16, SD 0.6 | 4.7 (4, 7, 3) | 6.7, SD 3.1 (6, 4, 10) |

SD is the sample standard deviation over the passes. A list counts as right only when it is exact (precision and
recall 1.0).

## The seal

| | |
|---|---|
| Seal commit | `e9c08a03c227736bf994cf072cb4b9e1a85f634a`, 2026-12-09 23:21:50 UTC, local, pushed with the rest on Friday |
| `questions.json` | sha256 `3bfa521fad40d1cbd97688d3f3b5d620ba338d0adb7d4738db509c935ac25d79` |
| `ground_truth.json` | sha256 `46369b91f6c496753291f09456970a692b89d26dd2aded954209c0207f0e2c57` |
| Store | `store-v10.rl`, sha256 `14b23fed2d2c081be6ce3483836b52eff2d6a0be5938fa52993ca7de531bd009`, 249,059 nodes, 1,011,124 relationships, read on a copy opened `read_only=True` |
| First answering agent started | 2026-12-09 23:22:16 UTC (26 s after the seal) |
| Last answering agent ended | 2026-12-10 00:18:10 UTC |

The seal also fixed the grader (`grade_v10.py`), the prompts (`prompts/`), the order of the questions in each pass and
the random order of the web subset (`plan.json`). Nothing in the key, the grader or the prompts changed after the
seal: `git diff e9c08a0 HEAD -- bench/v10/questions.json bench/v10/ground_truth.json bench/v10/grade_v10.py
bench/v10/prompts bench/v10/plan.json` is empty. What the seal
proves and does not prove is in `SEAL.md`.

## Setup

**Model.** Claude Opus 5.5, as Claude Code sub-agents (general-purpose), the same in both arms, on a subscription: no
API spend, no OpenRouter call. Each agent got a packet of at most 10 questions, in a seeded order that differs per pass,
and never saw `ground_truth.json`, the Cypher or another agent's answers. At most 4 agents ran at a time.

**Graph arm.** One tool: `curl` to the Whopakit API serving store v10 on the local machine (`GET /api/...`,
`GET /openapi.json`, and the 10 food tools of the MCP server by `POST /tools/mcp`). No web, no file of the machine, no
Cypher endpoint, and the what-if and agent routes off limits. Prompt: "Use the tools you are given. Answer only from
what the tools return; if the tools cannot tell, say you don't know."

**Web arm.** Two tools: web search and web fetch. Our own material excluded (whopakit.org, same-plant.vercel.app,
github.com, githubusercontent.com, devpost.com, *.scw.cloud), passed as `blocked_domains` in every search. At most 2
searches and 5 fetches per question. Prompt: "Use web search. Answer only from what you find; if you cannot find it,
say you don't know." Fetching an API directly was allowed and the agents used it a lot: the Open Food Facts product
and search APIs, RappelConso's open data API on data.economie.gouv.fr, the French company register API.

**Passes and budget.** The graph arm answered all 39 questions three times. The web arm had 150 web searches for the
whole benchmark: pass 1 asked all 39 questions and used 26 searches, so by the sealed rule (K = searches left / 4)
passes 2 and 3 asked the first 31 questions of the sealed random order. Left out of passes 2 and 3: Q04, Q05, Q07, Q10,
Q21, Q24, V01, V11. The web arm used 60 searches in all.

**Questions.** The 25 questions of the v9 benchmark (same wording), plus 14 on v10: V01 to V04 corporate groups
(OWNED_BY, OPERATED_BY, PART_OF), V03, V04, V05 and V07 ingredients (HAS_INGREDIENT, CONCERNS_INGREDIENT, IS_A), V06 to V08 the
three outer rings of recall 4157, V09 and V10 the oval health mark against the barcode (recall 17265), V11 to V13
European recalls, V14 a single fact. 19 questions are lists or counts, 20 are single facts. Every answer is computed by
the Cypher stored with it (`questions_v10.py`, `ground_truth.json`).

Two v9 answers changed on v10, with the wording kept: Q20 grows from 3 to 104 barcodes (the allergen data was fixed in
store v9, after the v9 audit found it stale), and Q23 keeps 29 once the Cypher filters on RappelConso, as the question
says (the graph now also holds 5 notices from other countries naming that plant).

## Per question

| # | Layer | Kind | graph 1 | graph 2 | graph 3 | web 1 | web 2 | web 3 |
|---|---|---|---|---|---|---|---|---|
| Q01 | v9 | barcode recall status (recalled) | right | right | right | right | right | right |
| Q02 | v9 | recall notices of a barcode | right | right | right | right | right | right |
| Q03 | v9 | barcode recall status (clean) | right | right | right | right | right | right |
| Q04 | v9 | barcode recall status (clean) | right | right | right | right | . | . |
| Q05 | v9 | Nutri-Score | right | right | right | right | . | . |
| Q06 | v9 | NOVA group | right | right | right | right | right | right |
| Q07 | v9 | high-risk additives | right | right | right | wrong, F1 0.40 | . | . |
| Q08 | v9 | plant behind a barcode | right | right | right | right | right | right |
| Q09 | v9 | company behind a store brand | right | right | right | right | right | right |
| Q10 | v9 | company behind a store brand | right | right | right | right | . | . |
| Q11 | v9 | town of a plant | right | right | right | right | don't know | right |
| Q12 | v9 | same plant, two barcodes | right | right | right | right | right | right |
| Q13 | v9 | date of a recall | right | right | right | right | right | right |
| Q14 | v9 | plant named on a recall | right | right | right | right | right | right |
| Q15 | v9 | company behind a recall | right | right | right | wrong | right | right |
| Q16 | v9 | sister products count | right | right | right | don't know | wrong (146) | wrong (149) |
| Q17 | v9 | sister products already recalled | right | right | right | don't know | right | wrong (8) |
| Q18 | v9 | sister products recalled later | right | right | right | right | right | don't know |
| Q19 | v9 | sister products sold in Germany | right | right | right | don't know | right | right |
| Q20 | v9 | sister products with the allergen (104) | F1 0.98 | F1 0.99 | F1 0.99 | F1 0.67 | don't know | F1 0.96 |
| Q21 | v9 | other recalls at the same plant | right | right | right | right | . | . |
| Q22 | v9 | sister products count | right | right | right | right | don't know | wrong (51) |
| Q23 | v9 | recall count of a plant | right | right | right | right | wrong (28) | wrong (35) |
| Q24 | v9 | brands out of one plant | right | right | right | right | . | . |
| Q25 | v9 | products of a plant sold in Germany | right | right | right | right | right | F1 0.50 |
| V01 | groups | group behind the plant of a recall | right | right | right | wrong (Cobevial) | . | . |
| V02 | groups | group that owns a brand | right | right | right | right | right | right |
| V03 | groups + ingredients | other plants of the group using the ingredient | right | right | right | F1 0.67 | don't know | wrong |
| V04 | groups + ingredients | their products, counted | right | right | right | wrong (7) | don't know | wrong (1) |
| V05 | ingredients | contaminated raw material of a recall | right | right | right | right | right | right |
| V06 | rings | ring 1 of recall 4157 | right | right | right | wrong (262) | wrong (262) | wrong (262) |
| V07 | rings | ring 2 of recall 4157 | right | right | right | wrong (61,093) | wrong (61,463) | wrong (61,093) |
| V08 | rings | ring 3 of recall 4157 | right | right | right | don't know | don't know | don't know |
| V09 | oval | plant Open Food Facts gives for a recalled barcode | right | right | right | right | right | right |
| V10 | oval | is my pack covered (oval scope) | right | right | right | right | right | right |
| V11 | eu | foreign authorities naming a plant | right | right | right | don't know | . | . |
| V12 | eu | plant behind a product recalled abroad | right | right | right | right | right | right |
| V13 | eu | countries recalling one barcode | right | right | right | right | don't know | don't know |
| V14 | simple | date of a recall | right | right | right | right | right | right |

"." = not asked in that pass (web subset). By layer, all passes pooled: the graph arm 72 of 75 on v9 questions and 42 of
42 on v10 questions; the web arm 45 of 63 on v9 questions, and on v10: oval 6 of 6, single facts (V05, V14) 6 of 6,
groups 3 of 4, European recalls 4 of 7, rings 0 of 9, group by ingredient 0 of 6.

## Time and effort

| Arm | Answers | Time per question | Tool use per question | Tokens (harness count) |
|---|---|---|---|---|
| graph | 117 | 41 s mean, 39 s median | curl calls: median 2, mean 9.2, max 238 (Q20) | about 2.0 million, about 17,000 per answer |
| web | 101 | 62 s mean, 58 s median | 0.6 searches and 2.9 fetches | about 1.4 million, about 14,000 per answer |

Time per question is the wall time of the agent's packet divided by its questions (from the first to the last event
of its transcript). 24 agents in all, 56 minutes of wall clock, 80 agent-minutes for the graph arm and 103 for the web
arm. Two questions drive the graph arm's effort: Q20 (the API caps the lists it returns, so an agent needed 230 to 260
calls to rebuild a 104-barcode list) and V03/V04 (no route crosses a group with an ingredient, so agents went plant by
plant, or read the difference between the ring 3 of two recalls of the same plant).

## Audit: where the web knows more, and the debatable keys

Every web answer graded wrong was compared with the graph by hand. The key was not changed; this is where it can be
argued with.

1. **V07 (ring 2 count) is the most debatable key.** The question asks for products "in Open Food Facts" that list
   chili or cayenne pepper. The graph holds about 161,000 Open Food Facts products, all of them with a plant code: the
   key, 3,552, counts those. Live Open Food Facts has about 61,000 such products worldwide, which is what the web arm
   counted. Both are right about different sets; the wording does not say "with a health mark".
2. **Snapshot against live data (V06, Q16, Q17, Q22, Q20).** The web arm counted the live Open Food Facts database: 262
   products for the plant of recall 4157 against 247 in our snapshot (the web also counted the "UE" spelling of the
   same mark), 146 or 149 against 142 for the Morbier plant, 51 against 45 for the onigiri plant. On Q20 it found 112
   barcodes with milk on the live site, several of which have milk only as a trace in our snapshot. Our counts are
   exact for the snapshot the store was built from; they age.
3. **Group membership (V01, V03, V04, V08).** The web found that Groupe Alliance is itself held by the producers'
   cooperative Cobevial (regional press, September 2026), so the "top of the ownership chain" in V01 can be argued; our
   register links stop at Groupe Alliance. From the French company register it also found companies that Groupe
   Alliance chairs and that the graph does not attach to the group (Tradition Frais, Sauvage Viandes, Fineltaa,
   Sodeleg, Nerevia), and one product, Carrefour Extra chicken rillettes with chili (3560071431778), which live Open Food
   Facts also links to FR 72.080.007, a plant of the group, while our snapshot links it to Bahier only. The keys of V03,
   V04 and V08 (2 plants, 34 products, 536 products) are what the graph holds; the real figures may be higher.
4. **Q23 (recall count of a plant).** One web pass counted 35: six more RappelConso notices name "fabricant Jean Perrin
   (FR 25.155.001 CE)" in their text while printing another mark (an aging cellar). The key counts notices whose
   printed health mark is the plant's (29). "Name the plant" covers both readings.
5. **Q07 (high-risk additives)** depends on our rating scale; the web used Open Food Facts' overexposure scale and
   found E250, E339 and E452. Same caveat as in v9.

Not debatable, but worth reading: Q15, the web once answered Marco Polo Foods, the former name of Foodiz Fresh (it said
so in pass 3); Q22, two graph agents noticed that a Carrefour onigiri at that plant (3523680507999) may be the recalled
pack under another barcode, which would make 44; V11, the graph also links a Slovenian notice to the Morbier plant, but
by barcode only, and every graph agent left it out as the question asks ("name the plant"); V13, the web could not open
the official Belgian and Dutch pages in passes 2 and 3 (captcha, 404) and said "don't know" rather than guess.

What the graph arm could not do is as telling as its score: the API reported 60 milk-handling sister products for
recall 8761 where the graph has 104 (a count taken after a `LIMIT 60`), lists 24 of them, caps sister lists at 200 and
a plant's products at 80. The graph knew the answer; the API made the agent work for it.

## Rule checks

From the agents' transcripts (`answers/<arm>/pass<k>/<packet>.audit.json`):

- No graph agent read a file, called another host or a forbidden route; one command wrapped `curl` in `time ( ... )` and
  used curl's URL globbing (about 1,250 GET requests in one call).
- No web agent used a tool other than web search and fetch (and the tool loader), nor fetched an excluded domain. One
  search of 60 was sent without `blocked_domains`; one question went over the fetch cap (Q21, pass 1: 8 fetches, 5
  allowed). Both are kept and scored as is.
- Never more than 4 agents at a time.

## Caveats

- **Our questions, our key.** We wrote the questions, and the key is the graph. 19 of 39 need a join or a count, where a
  graph should help; the 14 v10 questions start from recalls we showcase (4157, 17265). The audit lists five keys that
  can be argued with.
- **One model.** Claude Opus 5.5 in both arms. A GPT arm will follow, on the same sealed key.
- **Packets share context.** An agent answering 10 questions can reuse what it learned on one for another (several did,
  on recall 4157). The order changed in every pass.
- **The web arm is a strong one.** It could call public APIs, which turns Open Food Facts and RappelConso into
  databases; with search engine results alone it would score lower. It also met many HTTP 503 errors from Open Food
  Facts during the run.
- **Three passes are few** for a standard deviation; the graph arm's SD of 0 says its answers are stable, not that they
  can never vary.

## Files

- `SEAL.md`, `questions.json`, `ground_truth.json`, `questions_v10.py`: the sealed key and how to recompute it.
- `plan.json`, `packets.py`, `prompts/`, `make_prompt.py`: the packets and the exact prompts.
- `answers/<arm>/pass<k>/<id>.json`: every raw answer (the agent's own block), with its packet, time and calls;
  `answers/<arm>/pass<k>/<packet>.txt`: the whole reply; `<packet>.audit.json`: tools used, searches, fetched URLs.
- `grade_v10.py` and `results_v10.json`: grading and every graded answer.

Rerun the grading: `python3 grade_v10.py` from this folder. Recompute the key: `python questions_v10.py --local
<copy of store-v10.rl>` with relate-db installed.

Data: Open Food Facts (ODbL), RappelConso (Licence Ouverte 2.0), European authorities as listed in `docs/EUROPE.md`.
