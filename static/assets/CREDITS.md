# Same Plant: asset credits

## AI-generated images
Model: `google/gemini-nano-banana-2.1` via OpenRouter, generated on 2026-12-08.
Total cost for both series: 0.2920 USD (8 generations, no retake).

### v4 terroir, daylight (current: hero, plant, shelf, cascade)
Cost: 0.1468 USD (4 generations).

| File | Prompt idea |
|---|---|
| hero.webp, hero-800.webp | Wedge of farmhouse cheese with a natural rind on a pale wooden board, card with the oval mark and the fictional code FR 00.000.000 CE, sage, linen, terracotta |
| plant.webp, plant-800.webp | Countryside dairy among green meadows in morning light, white vans leaving in several directions |
| shelf.webp, shelf-800.webp | Bright grocery shelves, unbranded fresh products, terracotta tags (recalled) and grey tags (to check) |
| cascade.webp, cascade-800.webp | Row of farmhouse cheeses and jars on a shelf, some with a terracotta tag, like falling dominoes |

### v1 dark, night (backup: *-dark.webp, *-dark-800.webp)
Cost: 0.1452 USD (4 generations).

| File | Prompt idea |
|---|---|
| hero-dark.webp | Vacuum pack of cured ham, oval mark with the fictional code FR 00.000.000 CE, pink and turquoise rim light |
| plant-dark.webp | Night aerial view of a food plant, truck light trails radiating to many destinations |
| shelf-dark.webp | Dark refrigerated aisle, some unbranded packs ringed in red (recalled), others in grey (to check) |
| cascade-dark.webp | Abstract row of packages turning red one by one, like glowing dominoes |

The code on the hero oval is fictional. No real brand, logo or plant number appears on any image.
Source size 1376x768, converted to WebP (1600 px and 800 px wide, quality 80) with Pillow.

## Hand-made (no AI)
- Icons `icon-*.svg`: drawn by hand, 24x24 grid, stroke 1.75, `currentColor`.
- `logo.svg`, `favicon.svg` (v4 terroir): drawn by hand; wordmark converted to outlines from Fraunces (SOFT 100, WONK 1, weight 700; SIL Open Font License), so no web font is needed.
- `oval-mark.svg`, `oval-mark-blank.svg`, `logo-mono.svg`, `logo-dark.svg`, `favicon-dark.svg`: drawn by hand; text converted to outlines from Space Grotesk Bold (SIL Open Font License).
- `og-image.png` (v4 terroir): HTML page captured with Playwright (Fraunces, Nunito Sans), framed photo from the v4 `hero` image.
- `og-image-dark.png` (v1): HTML page captured with Playwright (Space Grotesk, Inter), background from the v1 dark `plant` image.
- The code FR 25.155.001 CE on the oval mark is the demo example from the brief.
