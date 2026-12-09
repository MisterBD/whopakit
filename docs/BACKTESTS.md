# Backtests on official recalls

The measured strength of the three rings, and the shared-plant allergen check. Back to the [README](../README.md).

All of them replay the French notices (RappelConso, March 2021 to 8 December 2026) day by day: notices are taken as published at each date, but product-to-plant links, plant sizes and ingredient lists come from today's Open Food Facts. This is a **retrospective reconstruction, not a prediction made at the time**. 71% of notice-to-plant links come from the health mark printed in the notice itself, and 98% of the recalled products tied to a plant by barcode (2,537 of 2,584) already had their Open Food Facts page before the notice.

**Episodes.** Two notices belong to the same episode if they share a hazard and come within 7 days of each other (chained), share a lot number, or recall the same product. A later notice counts only if it starts another episode; otherwise the same affair, continuing, would count as a new event. The headline numbers are one per episode.

| Ring (90-day window) | Every notice | **One per episode** | Conservative, per episode |
|---|---|---|---|
| 1. Same plant | x8.32 (7.44 to 9.22) | **x4.08 (3.47 to 4.72)** | x2.09 (1.76 to 2.43) |
| 2. Same ingredient, contaminants | x2.88 (1.38 to 5.12) | **x0.80 (0.41 to 1.66)** | x1.09 (0.56 to 2.39) |
| 2. Same ingredient, undeclared allergens | x1.73 (1.37 to 2.14) | **x1.73 (1.37 to 2.14)** | x1.59 (1.20 to 2.01) |
| 3. Same group | x1.10 (0.86 to 1.58) | **x1.05 (0.81 to 1.49)** | x0.82 (0.59 to 1.05) |

95% bootstrap intervals. Conservative: rings 1 and 3 against similar plants that also had recalls before; ring 2 with a 90-day lookback, which leaves the 2021 wave out.

- **Ring 1, same plant: about 4 times.** After a first recall at a plant (no notice in the 180 days before), a new episode reached the same plant within 90 days in 14% of cases (175 of 1,222 first recalls at 799 plants), against 3.5% for similar plants on the same days (same country, same kind of code, size within 30%, no notice in the 180 days before). In half of the cases with a later notice (182 of 357), every later notice belonged to the same episode. Counting every notice gives x8.32 (357 of 1,222, 29.2%): that is the figure `GET /api/recalls/cascade-backtest`, the MCP tool `recall_cascade_backtest` and [the app's cascade page](https://whopakit.org/#/allergens?casc) show ([cascade_backtest.py](../cascade_backtest.py)).
- **Ring 2, same ingredient: moderate, within the current episode.** When a notice names a contaminated ingredient, the other products that list it (or a kind of it) are recalled about 3 times as often within 90 days as products of the same category without it (274 recalls among 125,961 product follow-ups, against 95 expected). Nearly all of it is one episode, the 2021 ethylene oxide wave in locust bean gum (E410) and guar gum (E412): ring 2 shows how far a contamination reached, not a new one coming later. Undeclared allergens hold per episode (x1.73, 226 events), but the app does not draw them as a ring.
- **Ring 3, same group: context, not a signal.** After a first recall at a plant, the group's other plants got a notice within 90 days in 3.2% of plant pairs (184 of 5,749; 576 first recalls in 173 groups), against 2.9% for similar plants outside the group. The group shows who runs this plant and which other plants they run, not which one comes next.

Rerun (about 40 seconds and 1.5 GB of memory): `python ring3_backtest.py store/sameplant.rl -o ring3.json` (the table is its key `summary`), then `python verify_episodes.py store/sameplant.rl ring3.json`, written separately (its own Cypher, its own episodes, its own bootstrap loop), which recomputes all 33 numbers and exits with code 0 only if they agree. On 9 December 2026 they agreed, 33 of 33.

**Shared-plant allergens** (`GET /api/allergens/backtest`, MCP tool `allergen_backtest`). Of the 94 "undeclared allergen" recalls tied to a plant whose other products have allergen data, **80 (85.1%)** had another product of the same plant that already listed the allergen in Open Food Facts. Baselines: 74.1% for plants with about as many products with allergen data, 46.6% for a plant picked at random.
