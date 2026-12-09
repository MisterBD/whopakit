# Two backtests on official recalls

The measured strength of ring 1 (same plant), and the shared-plant allergen check. Figures for store v9 (9 December 2026). Back to the [README](../README.md).

Both use the French notices (RappelConso); plant size and allergen data come from today's Open Food Facts snapshot. A lead, not a prediction.

**What happened next at the same plant** (`GET /api/recalls/cascade-backtest`, [cascade_backtest.py](../cascade_backtest.py), MCP tool `recall_cascade_backtest`, [in the app](https://whopakit.org/#/allergens?casc)). After a first recall at a plant (no notice in the 180 days before, picked with only what was published by that day), **about 3 in 10 plants get another notice within 90 days** (357 of 1,222, 29.2%), **against fewer than 1 in 25 similar plants** (same country, code type and size, quiet on the same day: 3.5%). That is **about 8 times more often** (x8.3, 95% interval 7.4 to 9.2), and **still about 4 times** (x4.2, 3.8 to 4.7) against similar plants that also had recalls before, the conservative figure. In 49% of these follow-ups the later notice names another brand: other brands, same plant. RappelConso notices from 2021 to December 2026, 1,222 first recalls at 799 plants; the 30 and 180 day windows, hazards, plant sizes, years and robustness checks are in the same answer.

**Shared-plant allergens** (`GET /api/allergens/backtest`, MCP tool `allergen_backtest`). Of the 94 "undeclared allergen" recalls tied to a plant whose other products have allergen data, **80 (85.1%)** had another product of the same plant that already listed the allergen in Open Food Facts. Baselines: 74.1% for plants with about as many products with allergen data, 46.6% for a plant picked at random.

{{V10:backtests_rings_2_3}}
