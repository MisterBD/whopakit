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

## Brand logos (`logos/`)
Credit line shown in the app: "Logos: Wikimedia Commons via Wikidata, and brand websites. Trademarks belong to their owners."
- `logos/logos.json` lists every logo, read by `logos/logos.js` (`window.SPLogos`). Each entry has a `source`:
  - `wikidata` (and the first 65 entries, which have no `source` field): Wikidata property P154, file displayed live from Wikimedia Commons, never copied. `commons`: a Commons file not linked from Wikidata. The licence of each file is in its entry.
  - `site`: logo copied from the brand's or the retailer's official website into `logos/files/`. `kaito`: same, the file was located by a browsing agent, then downloaded and checked by hand here. The `origin` field keeps the URL of the original file.
  - `image-search`: logo found by image search (Google Images, Bing Images, then DuckDuckGo and Brave image search), then taken from the most reliable page found (retailer or brand owner site, trademark register, official social account, trade press) into `logos/files/`. The `page` field gives that page, `origin` the file URL, and `note` says when the file was cropped or edited (for example an emblem kept without its wordmark, or a foreign market badge removed).
  - `pack-photo` (added on 2026-12-09, 47 logos): for brands with no usable logo online, the logo was cropped from the front photo of one of their products on Open Food Facts (photos by Open Food Facts contributors, CC BY-SA 3.0), or once from a product image on the retailer's website. A vision model (`google/gemini-3.1-flash-lite` via OpenRouter, 0.12 USD for about 300 calls) only gave the position of the logo on the photo; every crop was then checked by eye, and kept only when it was sharp and the same logo appeared on at least two different packs. The `page` and `origin` fields give the product page, `note` the second product checked.
- Trademarks belong to their owners; the logos are only shown to identify the brands.
- Local files were normalised: SVG cleaned (no script, foreignObject, external link or event handler) and cropped tight; raster cropped, at most 256 px and 30 KB each.

## Demo video (`../media/same-plant-demo-web.mp4`)
- Screen captures of the app running on the real data (Playwright), plus animated scenes rendered with Three.js.
- Voice-over and instrumental music generated with AI (text to speech and music).
- The opening card shows the fictional mark `FR 00.000.000 CE`.

## JavaScript libraries served from this site
- `static/galaxy/vendor/`: graphology 0.26.0 and graphology-library 0.8.0 (Guillaume Plique, MIT licence), sigma 3.0.2 (sigma.js contributors, MIT licence), unmodified minified builds from npm.
