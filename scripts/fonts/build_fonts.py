"""Rebuild the small fonts that scripts/schema_figure.py embeds in the SVG figures (run once, not at figure time).

GitHub shows a README SVG through <img>, which loads no web font: the figure carries its own fonts as base64.
This script pins the site's variable fonts to the few instances the figure uses, keeps only printable ASCII
and a handful of signs, and writes WOFF2 files plus metrics.json (advance widths, for text measuring).

Usage (needs fontTools and brotli, not needed by the figure script itself):
    python scripts/fonts/build_fonts.py FRAUNCES.woff2 NUNITO_SANS.woff2 JETBRAINS_MONO.woff2
with the variable "latin" files Google Fonts serves for Fraunces (opsz, wght, SOFT, WONK), Nunito Sans
(wght, opsz) and JetBrains Mono (wght). All three are under the SIL Open Font License 1.1 (OFL.txt).
"""
import json, os, sys

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

HERE = os.path.dirname(os.path.abspath(__file__))
CHARS = [*range(0x20, 0x7F), 0xA0, 0xB7, 0xD7, 0x2019, 0x2190, 0x2192]
# (output name, source index, axis values, OpenType features kept)
INSTANCES = [
    ("fraunces-700", 0, {"opsz": 72, "wght": 700, "SOFT": 100, "WONK": 1}, ["kern", "liga"]),
    ("nunitosans-400", 1, {"wght": 400, "opsz": 12}, ["kern", "liga"]),
    ("nunitosans-700", 1, {"wght": 700, "opsz": 12}, ["kern", "liga"]),
    ("nunitosans-800", 1, {"wght": 800, "opsz": 12}, ["kern", "liga"]),
    ("jetbrainsmono-400", 2, {"wght": 400}, ["kern"]),
    ("jetbrainsmono-600", 2, {"wght": 600}, ["kern"]),
]


def main(sources):
    metrics = {}
    for name, src, axes, feats in INSTANCES:
        font = TTFont(sources[src])
        axes = {k: v for k, v in axes.items() if k in {a.axisTag for a in font["fvar"].axes}}
        font = instantiateVariableFont(font, axes)
        opts = subset.Options()
        opts.layout_features = feats
        opts.flavor = "woff2"
        opts.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]
        opts.notdef_outline = True
        sub = subset.Subsetter(opts)
        sub.populate(unicodes=CHARS)
        sub.subset(font)
        out = os.path.join(HERE, name + ".woff2")
        font.flavor = "woff2"
        font.save(out)
        cmap, hmtx, upm = font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm
        metrics[name] = {"upm": upm, "adv": {chr(c): hmtx[g][0] for c, g in sorted(cmap.items())},
                         "ascent": font["hhea"].ascent, "descent": font["hhea"].descent}
        print(f"{out}: {os.path.getsize(out)} bytes, {len(cmap)} characters")
    with open(os.path.join(HERE, "metrics.json"), "w") as fh:
        json.dump(metrics, fh, separators=(",", ":"), ensure_ascii=True)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(sys.argv[1:])
