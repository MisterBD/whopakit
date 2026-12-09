# Seal of the v10 benchmark key

The questions and their answers were frozen and committed **before any answering agent saw a question**. The key is
never changed after this commit. Anything added later (answers, grading, results) comes in later commits, so the git
history shows what was known when.

## What is sealed

| File | sha256 |
|---|---|
| `questions.json` (what the answering agents see: question, answer format; no answer, no Cypher) | `3bfa521fad40d1cbd97688d3f3b5d620ba338d0adb7d4738db509c935ac25d79` |
| `ground_truth.json` (answers, Cypher and parameters of each answer, accepted aliases, store sha256, UTC date) | `46369b91f6c496753291f09456970a692b89d26dd2aded954209c0207f0e2c57` |

Sealed with them, so the protocol is fixed too:

| File | Role | sha256 |
|---|---|---|
| `questions_v10.py` | the 39 questions and their Cypher; recomputes both JSON files | `4f2fe7d514b661532deb6f7b0351c711dc33af3e0292974e085bf38c6d104be1` |
| `grade_v10.py` | strict grading (the v9 rules of `../grade.py`, plus plant-code lists) | `f2b9cca20b5b4929c2f5e8f16282c12b64373d67a9400cac5cbeac55e9a72dab` |
| `../grade.py` | the v9 grader, imported as is | `5009a829fbd9520669d62846add328f3971cf76e21b52a4734160125e35b058c` |
| `packets.py`, `plan.json` | seeded order of the questions in each pass, packets of 10 at most, random order of the web subset | `4ac07a37f7fbb11c82e8a69201e6124ec7fb7213def82e007b1d233e4bd68f20`, `bc51e24aa593f9b33f3a70d8393a2236782465f47dadea48ee11f5b3dcc6eced` |
| `make_prompt.py`, `prompts/graph.txt`, `prompts/web.txt` | the exact prompt of every answering agent | `ee26bb2309cbe9d0015cca2e093c597be1b772e7b5e7c23bb96ead151919b4a4`, `8f0044e2c25354d9a37cf160a5d3ce08db545fda76974f15bb1a72a548b4b0ff`, `b7a9621ac15b20879e158c3e5c345110505d47c4dbab024b2f3b123416009902` |

## Where the answers come from

- Store v10 of Whopakit, `store-v10.rl`, sha256 `14b23fed2d2c081be6ce3483836b52eff2d6a0be5938fa52993ca7de531bd009`
  (249,059 nodes, 1,011,124 relationships), read on a copy opened `read_only=True` with relate-db 1.5.0. The sha256 of
  the copy was the same before and after the computation.
- Ground truth computed on 2026-12-09 at 23:21 UTC (`computed_utc` in `ground_truth.json`).
- Recompute: `python questions_v10.py --local <copy of store-v10.rl>` (prints every answer; `--write` rewrites the
  two JSON files, byte for byte the same apart from `computed_utc`).

## The rules, fixed now

1. **The key is frozen before any pass.** No answer, alias, wording or Cypher in `questions.json` or
   `ground_truth.json` changes after this commit. A question whose key turns out to be debatable stays as it is and
   is discussed in the audit of `RESULTS.md`, scored as sealed.
2. Grading is automatic and strict (`grade_v10.py`). If a grading bug shows up after the passes, the fix goes in a
   separate commit that says why, applies to both arms, and `RESULTS.md` reports the score before and after.
3. Two arms, the same model (Claude, run as Claude Code sub-agents), 3 passes each:
   - **graph**: only `curl` to the Whopakit API of store v10 (`GET /api/...`, `GET /openapi.json`, and the food MCP
     tools by `POST /tools/mcp`); no web, no file of the machine; the what-if and agent routes are off limits;
   - **web**: only web search and web fetch, our own sites excluded (whopakit.org, same-plant.vercel.app, github.com,
     githubusercontent.com, devpost.com, *.scw.cloud); at most 2 searches and 5 fetches per question.
4. Budget: 150 web searches for the whole benchmark. Pass 1 of the web arm asks all 39 questions; passes 2 and 3 ask
   the first K questions of the random order in `plan.json` (`web_subset_order`), K set by the searches left after
   pass 1. The graph arm asks all 39 questions in every pass.
5. Packets of at most 10 questions per agent, in the seeded order of each pass, at most 4 agents at a time. An agent
   never sees `ground_truth.json`, the Cypher, or any other answer.
6. Every reply is kept raw, one JSON per question, arm and pass (`answers/`), with the time and the calls.

## Timestamp

This commit is local when it is made, and nothing is pushed before the benchmark is over. Its hash is written in
`RESULTS.md` and in the run log, next to the time of the first pass. A commit date proves nothing on its own (we set
it ourselves). The third-party timestamp will be the public push of the repository, planned for Friday
11 December 2026: from then on anyone can check that this commit, with these two sha256, comes before the commits
that hold the answers and the results, and that the key was not touched in between. What the push cannot prove is
the hour of the passes; the raw replies in `answers/` and their times are our record of it.
