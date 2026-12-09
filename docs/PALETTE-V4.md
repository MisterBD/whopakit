# Same Plant design note: palette v4 "terroir"

The look of a small grocery and a farmhouse label: soft pastel colours, rounded shapes, the oval EU health mark as the main motif. Every colour has one job, so a screen can be read before it is understood. The tokens live in [`static/theme.css`](../static/theme.css) and are shared by the app, the agent page, the Galaxy and the deck.

## Colour roles

Each role has a flat colour (fills, dots, bubbles) and an ink (text and outlines on a light background).

| Role | Flat | Ink | Token |
|---|---|---|---|
| Plants, buttons, links (main colour, sage green) | `#8FB08F` | `#3F5E45` | `--sp-plant`, `--sp-plant-ink` |
| Recalls, and nothing else (terracotta) | `#C9654C` | `#8E3B28` | `--sp-recall`, `--sp-recall-ink` |
| Big brands, manufacturers (linen blue) | `#8FAAC8` | `#3E5F84` | `--sp-brand`, `--sp-brand-ink` |
| Supermarket own labels (apricot ochre) | `#E3AE62` | `#8A5A16` | `--sp-own`, `--sp-own-ink` |
| Countries, products to check (stone grey) | `#B3AEA4` | `#5F5A52` | `--sp-check`, `--sp-check-ink` |

Page and text:

| Use | Value | Token |
|---|---|---|
| Page background (chalk white, slightly green) | `#F7F8F4` | `--sp-bg` |
| Cards and boxes | `#EEF2EA` | `--sp-surface` |
| Borders | `#D8E0D2` | `--sp-border` |
| Main text | `#2F3A2F` | `--sp-text` |
| Secondary text | `#5F6B5F` | `--sp-text-2` |
| Cypher terminal, the only dark block | `#2F3A2F` background, `#EEF2EA` text, `#B9D3B4` keywords | `--sp-code-bg`, `--sp-code-text`, `--sp-code-kw` |

Rules:

- The background stays a cool, slightly green white: never cream, beige, kraft or pale yellow.
- Filled buttons are dark sage (`#3F5E45`) with white text, or sage (`#8FB08F`) with dark text. No white text on a light pastel, and no ochre text on a light background (contrast).
- Terracotta means "recall". It is never used as decoration.

## Type

- Titles: [Fraunces](https://fonts.google.com/specimen/Fraunces), soft variant (`font-variation-settings: "SOFT" 100, "WONK" 1`), weights 600 to 800.
- Text and interface: [Nunito Sans](https://fonts.google.com/specimen/Nunito+Sans), 400 to 800.
- Code and plant codes: [JetBrains Mono](https://fonts.google.com/specimen/JetBrains+Mono), 400 and 600.
- All three come from Google Fonts. The logo wordmark is converted to outlines, so it needs no web font.

## Shapes and spirit

- Generous radii (12 to 20 px) and very soft shadows.
- Icons drawn like a stamp or a grocery tag; the oval health mark is the recurring motif. In illustrations, the mark always reads the fictional code `FR 00.000.000 CE`.
- Brand logos sit in small white round bubbles outlined with their role colour (apricot for an own label, linen blue for a big brand).
- Photos are framed (white border, rounded corners, soft shadow), never used as a page background.
- No em dash or en dash in any text: colons, commas or parentheses instead.
