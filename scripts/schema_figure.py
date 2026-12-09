#!/usr/bin/env python3
"""Draw Whopakit's graph schema from the Relate store itself, so the figure is always true.

Every label, relationship type, count and property name in the figure is read from the file with Cypher;
nothing is typed by hand. Rerun it after each build:

    RELATE_TELEMETRY=0 python scripts/schema_figure.py store/sameplant.rl

writes, next to the README:
    docs/graph-schema.svg          docs/graph-schema-dark.svg            1200 px wide
    docs/graph-schema-compact.svg  docs/graph-schema-compact-dark.svg    600 px wide, for phones

GitHub shows README images through <img>, which loads no web font and runs no script: each SVG embeds small
subsets of the site's fonts (scripts/fonts/, SIL OFL) and animates the core walk with SMIL only (hidden when
the reader asks for reduced motion; --no-animation leaves it out).

Labels and relationship types the layout does not know yet (a new build) are drawn too, on extra rows, with
their counts and properties picked by a simple rule; give them a place in KNOWN and ROUTES to tune the look.

Options: --out DIR (default docs/), --store-name TEXT (the path printed in the caption, default store/<file>),
--date YYYY-MM-DD, --no-animation, --save-json FILE and --from-json FILE (render again without the store).
"""
import argparse, base64, datetime, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONT_DIR = os.path.join(HERE, "fonts")

# ---------------------------------------------------------------------------------------------- reading the store


def read_store(path):
    """Labels with counts, relationship types with start and end labels and counts, property keys per label."""
    os.environ.setdefault("RELATE_TELEMETRY", "0")
    import relate

    db = relate.connect(path, read_only=True)

    def rows(q):
        return [{k: r[k] for k in r.keys()} for r in db.execute(q, {})]

    labels = {r["l"]: int(r["c"]) for r in rows("MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS c")}
    nodes = int(rows("MATCH (n) RETURN count(n) AS c")[0]["c"])
    relationships = int(rows("MATCH ()-[r]->() RETURN count(r) AS c")[0]["c"])
    rels = {}
    q = "MATCH (a)-[r]->(b) RETURN labels(a) AS a, type(r) AS t, labels(b) AS b, count(*) AS c"
    for r in rows(q):
        key = ((r["a"] or ["(no label)"])[0], r["t"], (r["b"] or ["(no label)"])[0])
        rels[key] = rels.get(key, 0) + int(r["c"])
    props = {}
    for lab in labels:
        name = lab.replace("`", "``")
        q = f"MATCH (n:`{name}`) UNWIND keys(n) AS k RETURN k, count(*) AS c ORDER BY c DESC, k"
        props[lab] = [[r["k"], int(r["c"])] for r in rows(q)]
    return {
        "labels": labels, "nodes": nodes, "relationships": relationships,
        "rels": [[a, t, b, c] for (a, t, b), c in sorted(rels.items(), key=lambda kv: -kv[1])],
        "props": props,
    }


# ---------------------------------------------------------------------------------------------- what to show

# Role colours (palette v4) and pictograms per known label; anything else falls back to "stone" and a dot.
LABEL_STYLE = {
    "Plant": ("plant", "factory"), "Recall": ("recall", "warning"), "Product": ("pack", "pack"),
    "Brand": ("brand", "tag"), "BrandFamily": ("own", "tags"), "Country": ("stone", "flag"),
    "Additive": ("stone", "flask"), "Source": ("stone", "book"),
    "AgentRun": ("stone", "spark"), "AgentQuery": ("stone", "spark"),
}
# The most telling properties first; only keys that exist in the store are shown, at most four.
PREFERRED = {
    "Product": ["code", "name", "nutriscore", "our_score"],
    "Plant": ["code", "name", "town", "country"],
    "Recall": ["id", "date", "country", "hazard", "reason", "authority"],
    "Brand": ["key", "name"], "BrandFamily": ["key", "name"], "Country": ["code", "name"],
    "Additive": ["code", "name", "risk"], "Source": ["title", "year", "doi"],
}
FIRST_KEYS = ["id", "code", "key", "name", "title", "date", "country", "kind", "type"]
SKIP_KEYS = ("image", "url", "_url", "name_")

# (start label, type, end label) of the walk every recall page runs, and of the barcode scan.
CORE = {("Recall", "AT_PLANT", "Plant"), ("Product", "MADE_AT", "Plant"), ("Recall", "RECALLS", "Product")}
SCAN = {("Product", "HAS_BRAND", "Brand"), ("Brand", "IN_FAMILY", "BrandFamily")}


def shown_props(label, keys):
    """Pick 3 or 4 property names for a label, plus how many others the store holds."""
    present = [k for k, _ in keys]
    picked = [k for k in PREFERRED.get(label, []) if k in present][:4]
    if len(picked) < 3:
        rest = [k for k in present if k not in picked and not any(s in k for s in SKIP_KEYS)]
        rest.sort(key=lambda k: (FIRST_KEYS.index(k) if k in FIRST_KEYS else 99, present.index(k)))
        picked += rest[: 3 - len(picked)]
    return picked, len(present) - len(picked)


# ---------------------------------------------------------------------------------------------- fonts and text


class Fonts:
    FILES = {("serif", 700): "fraunces-700", ("sans", 400): "nunitosans-400", ("sans", 700): "nunitosans-700",
             ("sans", 800): "nunitosans-800", ("mono", 400): "jetbrainsmono-400", ("mono", 600): "jetbrainsmono-600"}
    CSS_NAME = {"serif": "WkSerif", "sans": "WkSans", "mono": "WkMono"}
    FALLBACK = {"serif": "Fraunces, Georgia, serif", "sans": "'Nunito Sans', Arial, sans-serif",
                "mono": "'JetBrains Mono', Menlo, monospace"}

    def __init__(self):
        with open(os.path.join(FONT_DIR, "metrics.json")) as fh:
            self.metrics = json.load(fh)

    def width(self, text, fam, wt, size, ls=0.0):
        m = self.metrics[self.FILES[(fam, wt)]]
        adv = m["adv"]
        units = sum(adv.get(c, adv.get("n", 500)) for c in text)
        return units / m["upm"] * size + ls * max(len(text) - 1, 0)

    def face_css(self):
        out = []
        for (fam, wt), name in self.FILES.items():
            with open(os.path.join(FONT_DIR, name + ".woff2"), "rb") as fh:
                b64 = base64.b64encode(fh.read()).decode("ascii")
            out.append(f"@font-face{{font-family:{self.CSS_NAME[fam]};font-weight:{wt};font-style:normal;"
                       f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
        return "\n".join(out)

    def family(self, fam):
        return f"{self.CSS_NAME[fam]},{self.FALLBACK[fam]}"


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def fmt(n):
    return f"{n:,}"


def unit(n):
    return "node" if n == 1 else "nodes"


def wrap(fonts, words, fam, wt, size, maxw, sep=" "):
    lines, cur = [], ""
    for w in words:
        trial = w if not cur else cur + sep + w
        if fonts.width(trial, fam, wt, size) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------------------------------------- themes

THEMES = {
    "light": {
        "bg": "#F7F8F4", "frame": "#D8E0D2", "card": "#EEF2EA", "pack": "#FFFFFF", "rule": "#C9D3C3",
        "text": "#2F3A2F", "text2": "#5F6B5F", "walk": "#3F5E45", "other": "#A3AD9F", "pill": "#F7F8F4",
        "oval": "#E4EDDF", "bubble_alpha": 0.30, "spark": "#FFFFFF", "shadow": ("#2F3A2F", 0.07),
        "roles": {"plant": ("#8FB08F", "#3F5E45"), "recall": ("#C9654C", "#8E3B28"), "brand": ("#8FAAC8", "#3E5F84"),
                  "own": ("#E3AE62", "#8A5A16"), "stone": ("#B3AEA4", "#5F5A52"), "pack": ("#8A968A", "#2F3A2F")},
    },
    "dark": {
        "bg": "#1C241D", "frame": "#334034", "card": "#252F26", "pack": "#2D382E", "rule": "#3F4D40",
        "text": "#EEF2EA", "text2": "#AAB8A8", "walk": "#B9D3B4", "other": "#5E6D5E", "pill": "#1C241D",
        "oval": "#283A2B", "bubble_alpha": 0.22, "spark": "#1C241D", "shadow": ("#000000", 0.30),
        "roles": {"plant": ("#8FB08F", "#B9D3B4"), "recall": ("#C9654C", "#EC9F89"), "brand": ("#8FAAC8", "#B7CBE2"),
                  "own": ("#E3AE62", "#EDC890"), "stone": ("#B3AEA4", "#D3CEC5"), "pack": ("#AEB8AA", "#EEF2EA")},
    },
}

# 24 x 24 pictograms, drawn with a round stroke.
ICONS = {
    "pack": "M6.5 9.5V21h11V9.5L15 5.5H9z M6.5 9.5h11 M9 5.5V3h6v2.5 M9.5 14h5 M9.5 17h3",
    "factory": "M3 21V11.5l5 3v-3l5 3v-3l4.5 2.7V4h3v17z M6.5 17.5h2 M11 17.5h2",
    "tag": "M12.2 3.5H5A1.5 1.5 0 0 0 3.5 5v7.2c0 .4.16.78.44 1.06l7.3 7.3a1.5 1.5 0 0 0 2.12 0l7.2-7.2a1.5 1.5 0 0 0 0-2.12l-7.3-7.3a1.5 1.5 0 0 0-1.06-.44z M8.2 8.2h.01",
    "tags": "M10.2 5.5H4.6A1.2 1.2 0 0 0 3.4 6.7v5.6c0 .32.13.62.35.85l6.2 6.2a1.2 1.2 0 0 0 1.7 0l5.6-5.6a1.2 1.2 0 0 0 0-1.7l-6.2-6.2a1.2 1.2 0 0 0-.85-.35z M7.2 9.3h.01 M13.6 3.5h1.6c.32 0 .62.13.85.35l5.2 5.2a1.2 1.2 0 0 1 0 1.7l-2.2 2.2",
    "flag": "M5.5 21.5V3.5 M5.5 4.5h12l-2.6 4.2 2.6 4.3h-12",
    "warning": "M10.3 4.4 2.9 17.6A2 2 0 0 0 4.6 20.6h14.8a2 2 0 0 0 1.7-3L13.7 4.4a2 2 0 0 0-3.4 0z M12 9.5v4.6 M12 17.2h.01",
    "flask": "M9 3.5h6 M10 3.5v5.8L4.8 18.6A1.6 1.6 0 0 0 6.2 21h11.6a1.6 1.6 0 0 0 1.4-2.4L14 9.3V3.5 M7.4 15h9.2",
    "book": "M12 6.6C10 5.1 7.2 4.6 3.6 5v13.8c3.6-.4 6.4.1 8.4 1.6 2-1.5 4.8-2 8.4-1.6V5c-3.6-.4-6.4.1-8.4 1.6z M12 6.6v13.8",
    "spark": "M12 3.5l1.9 5.3 5.3 1.9-5.3 1.9L12 17.9l-1.9-5.3-5.3-1.9 5.3-1.9z",
    "dot": "M12 5.5a6.5 6.5 0 1 0 0 13 6.5 6.5 0 1 0 0-13z M12 11.9h.01",
}


def icon(kind, cx, cy, size, color, width=1.8):
    s = size / 24
    return (f'<path d="{ICONS.get(kind, ICONS["dot"])}" transform="translate({cx - size / 2:.1f} {cy - size / 2:.1f}) scale({s:.4f})" '
            f'fill="none" stroke="{color}" stroke-width="{width / s:.2f}" stroke-linecap="round" stroke-linejoin="round"/>')


# ---------------------------------------------------------------------------------------------- geometry


class Box:
    """A label drawn as a card (rect) or, for Plant, as the oval of a health mark."""

    def __init__(self, label, cx, cy, w, h, oval=False):
        self.label, self.cx, self.cy, self.w, self.h, self.oval = label, cx, cy, w, h, oval

    def port(self, side, off=0.0, gap=7.0):
        """Point just outside the box on a side, with the outward normal."""
        cx, cy, w, h = self.cx, self.cy, self.w / 2, self.h / 2
        if self.oval:
            if side in ("top", "bottom"):
                y = h * math.sqrt(max(0.0, 1 - (off / w) ** 2))
                sgn = -1 if side == "top" else 1
                nx, ny = off / w ** 2, sgn * y / h ** 2
                n = math.hypot(nx, ny) or 1
                return (cx + off + nx / n * gap, cy + sgn * y + ny / n * gap), (nx / n, ny / n)
            x = w * math.sqrt(max(0.0, 1 - (off / h) ** 2))
            sgn = -1 if side == "left" else 1
            nx, ny = sgn * x / w ** 2, off / h ** 2
            n = math.hypot(nx, ny) or 1
            return (cx + sgn * x + nx / n * gap, cy + off + ny / n * gap), (nx / n, ny / n)
        if side == "top":
            return (cx + off, cy - h - gap), (0, -1)
        if side == "bottom":
            return (cx + off, cy + h + gap), (0, 1)
        if side == "left":
            return (cx - w - gap, cy + off), (-1, 0)
        return (cx + w + gap, cy + off), (1, 0)

    def toward(self, px, py, gap=7.0):
        """Point on the border in the direction of (px, py), with the outward normal: for routes nobody tuned."""
        dx, dy = px - self.cx, py - self.cy
        if self.oval:
            t = 1 / math.sqrt((dx / (self.w / 2)) ** 2 + (dy / (self.h / 2)) ** 2)
        else:
            t = min((self.w / 2) / abs(dx) if dx else 1e9, (self.h / 2) / abs(dy) if dy else 1e9)
        d = math.hypot(dx, dy) or 1
        return (self.cx + dx * t + dx / d * gap, self.cy + dy * t + dy / d * gap), (dx / d, dy / d)


def bez(p, t):
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p
    u = 1 - t
    return (u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3,
            u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3)


def cubic(pa, na, pb, nb, k=None):
    """Cubic from port A (leaving along na) to port B (arriving against nb)."""
    d = math.dist(pa, pb)
    k = d / 3 if k is None else k
    return [pa, (pa[0] + na[0] * k, pa[1] + na[1] * k), (pb[0] + nb[0] * k, pb[1] + nb[1] * k), pb]


def path_d(p):
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p
    return f"M{x0:.1f} {y0:.1f}C{x1:.1f} {y1:.1f} {x2:.1f} {y2:.1f} {x3:.1f} {y3:.1f}"


def reverse(p):
    return list(reversed(p))


# ---------------------------------------------------------------------------------------------- drawing pieces


class Figure:
    def __init__(self, fonts, theme):
        self.f, self.t = fonts, THEMES[theme]
        self.parts = []

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, fam, wt, size, color, anchor="start", ls=0.0, extra=""):
        ls_attr = f' letter-spacing="{ls:.2f}"' if ls else ""
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{self.f.family(fam)}" font-weight="{wt}" font-size="{size:.1f}" '
                 f'fill="{color}" text-anchor="{anchor}"{ls_attr}{extra}>{esc(s)}</text>')

    def role(self, label):
        return self.t["roles"][LABEL_STYLE.get(label, ("stone", "dot"))[0]]

    # ---- a label card
    def card(self, box, label, count, props, more, sizes):
        t, f = self.t, self.f
        flat, ink = self.role(label)
        x, y, w, h = box.cx - box.w / 2, box.cy - box.h / 2, box.w, box.h
        fill = t["pack"] if label == "Product" else t["card"]
        s = sizes
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{s["radius"]}" fill="{fill}" '
                 f'stroke="{flat}" stroke-width="1.6" filter="url(#sh)"/>')
        if s.get("compact"):  # one line: pictogram, name, count; no properties
            bx, by, br = x + s["pad"] + s["bubble"], y + h / 2, s["bubble"]
        else:
            bx, by, br = x + s["pad"] + s["bubble"], y + s["pad"] + s["bubble"], s["bubble"]
        self.add(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{br}" fill="{flat}" fill-opacity="{t["bubble_alpha"]}"/>')
        self.add(icon(LABEL_STYLE.get(label, ("stone", "dot"))[1], bx, by, br * 1.25, ink, 1.7))
        self.text(bx + br + 12, by + s["name"] * 0.35, label, "sans", 800, s["name"], t["text"])
        if s.get("compact"):
            uw = f.width(unit(count), "sans", 700, s["unit"])
            room = w - 2 * s["pad"] - 2 * br - 12 - f.width(label, "sans", 800, s["name"]) - 18 - uw - 7
            size = s["count"]
            while size > 22 and f.width(fmt(count), "serif", 700, size) > room:
                size -= 1
            base = by + size * 0.34
            self.text(x + w - s["pad"], base, unit(count), "sans", 700, s["unit"], t["text2"], "end")
            self.text(x + w - s["pad"] - uw - 7, base, fmt(count), "serif", 700, size, t["text"], "end")
            return
        cy = y + s["count_y"]
        num = fmt(count)
        self.text(x + s["pad"], cy, num, "serif", 700, s["count"], t["text"], extra=' font-variant-numeric="lining-nums"')
        nw = f.width(num, "serif", 700, s["count"])
        self.text(x + s["pad"] + nw + 7, cy, unit(count), "sans", 700, s["unit"], t["text2"])
        ry = y + s["rule_y"]
        self.add(f'<line x1="{x + s["pad"]:.1f}" y1="{ry:.1f}" x2="{x + w - s["pad"]:.1f}" y2="{ry:.1f}" stroke="{t["rule"]}" '
                 f'stroke-width="1.6" stroke-linecap="round" stroke-dasharray="0 5"/>')
        self.props_lines(x + s["pad"], y + s["props_y"], props, more, w - 2 * s["pad"], s, ink, s["max_prop_lines"])

    def props_lines(self, x, y, props, more, maxw, s, ink, max_lines, anchor="start"):
        t = self.t
        words = list(props) + ([f"+{more} more"] if more else [])
        lines = wrap(self.f, words, "mono", 400, s["prop"], maxw, sep=" · ")
        if len(lines) > max_lines:
            lines = lines[:max_lines]
        for i, line in enumerate(lines):
            yy = y + i * s["prop"] * 1.45
            if line.endswith(" more") and "+" in line:
                head, _, tail = line.rpartition("+")
                tail = "+" + tail
            else:
                head, tail = line, ""
            fam = self.f.family("mono")
            spans = f'<tspan fill="{t["text2"]}">{esc(head)}</tspan>'
            if tail:
                spans += f'<tspan fill="{t["text2"]}" fill-opacity="0.75">{esc(tail)}</tspan>'
            self.add(f'<text x="{x:.1f}" y="{yy:.1f}" font-family="{fam}" font-weight="400" font-size="{s["prop"]}" '
                     f'text-anchor="{anchor}">{spans}</text>')
        return len(lines)

    # ---- Plant, drawn as the oval health mark it is named by
    def oval(self, box, label, count, props, more, s):
        t = self.t
        flat, ink = self.role(label)
        cx, cy, rx, ry = box.cx, box.cy, box.w / 2, box.h / 2
        self.add(f'<ellipse class="halo" cx="{cx}" cy="{cy}" rx="{rx + s["ring"]:.1f}" ry="{ry + s["ring"]:.1f}" fill="none" '
                 f'stroke="{flat}" stroke-width="2.4" stroke-linecap="round" stroke-dasharray="0 7.5"/>')
        self.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{t["oval"]}" stroke="{ink}" stroke-width="4.2" '
                 f'filter="url(#sh)"/>')
        self.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx - 9:.1f}" ry="{ry - 9:.1f}" fill="none" stroke="{ink}" stroke-width="1.3"/>')
        self.add(icon("factory", cx, cy + s["o_icon"], s["o_icon_size"], ink, 1.8))
        self.text(cx, cy + s["o_label"], label.upper(), "sans", 800, s["o_label_size"], ink, "middle", ls=s["o_label_size"] * 0.28)
        self.text(cx, cy + s["o_count"], fmt(count), "serif", 700, s["o_count_size"], t["text"], "middle")
        self.text(cx, cy + s["o_unit"], unit(count).upper(), "sans", 700, s["unit"] - 1, t["text2"], "middle", ls=2.2)
        if s.get("compact"):
            return
        # widest line that fits inside the inner ellipse at this height
        yy = cy + s["o_props"]
        half = (rx - 22) * math.sqrt(max(0.0, 1 - ((yy - cy) / (ry - 9)) ** 2))
        self.props_lines(cx, yy, props, more, 2 * half, s, ink, 2, anchor="middle")

    # ---- an arrow
    @staticmethod
    def arrow_len(kind):
        return (13.0, 7.0) if kind != "other" else (10.0, 5.0)

    def edge(self, p, kind):
        """A cubic arrow; the stroke stops under the arrowhead."""
        (x2, y2), (x3, y3) = p[2], p[3]
        dx, dy = x3 - x2, y3 - y2
        d = math.hypot(dx, dy) or 1
        ux, uy = dx / d, dy / d
        alen, _ = self.arrow_len(kind)
        short = [p[0], p[1], p[2], (x3 - ux * alen * 0.8, y3 - uy * alen * 0.8)]
        self.edge_d(path_d(short), (x3, y3), (ux, uy), kind)

    def edge_d(self, d, tip, u, kind):
        t = self.t
        color = t["walk"] if kind in ("core", "scan") else t["other"]
        sw = {"core": 3.6, "scan": 4.2, "other": 1.8}[kind]
        alen, ahw = self.arrow_len(kind)
        (x3, y3), (ux, uy) = tip, u
        dash = ' stroke-dasharray="0 8.5"' if kind == "scan" else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"{dash}/>')
        bx, by = x3 - ux * alen, y3 - uy * alen
        self.add(f'<path d="M{x3:.1f} {y3:.1f}L{bx - uy * ahw:.1f} {by + ux * ahw:.1f}Q{bx + ux * 3:.1f} {by + uy * 3:.1f} '
                 f'{bx + uy * ahw:.1f} {by - ux * ahw:.1f}Z" fill="{color}" stroke="{color}" stroke-width="1.2" stroke-linejoin="round"/>')

    def label_width(self, rtype, count, s):
        return self.f.width(rtype, "mono", 600, s["pill_type"]) + 7 + self.f.width(fmt(count), "sans", 800, s["pill_count"])

    def pill(self, x, y, rtype, count, kind, s):
        t, f = self.t, self.f
        strong = kind in ("core", "scan")
        a, b = rtype, fmt(count)
        wa = f.width(a, "mono", 600, s["pill_type"])
        wb = f.width(b, "sans", 800, s["pill_count"])
        gap, pad, h = 7, 11, s["pill_h"]
        w = wa + gap + wb + 2 * pad
        stroke = t["walk"] if strong else t["other"]
        self.add(f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="{t["pill"]}" '
                 f'stroke="{stroke}" stroke-width="{1.6 if strong else 1.2}"/>')
        base = y + s["pill_type"] * 0.36
        self.text(x - w / 2 + pad, base, a, "mono", 600, s["pill_type"], t["walk"] if strong else t["text2"])
        self.text(x - w / 2 + pad + wa + gap, base, b, "sans", 800, s["pill_count"], t["text"])
        return w

    def side_label(self, x, y, rtype, count, kind, s, anchor="start"):
        """Type and count written beside a short straight arrow, with a halo in the page colour."""
        t, f = self.t, self.f
        a, b = rtype, fmt(count)
        wa = f.width(a, "mono", 600, s["pill_type"])
        wb = f.width(b, "sans", 800, s["pill_count"])
        total = wa + 7 + wb
        x0 = x if anchor == "start" else x - total
        halo = f' stroke="{t["bg"]}" stroke-width="5" stroke-linejoin="round" paint-order="stroke"'
        col = t["walk"] if kind in ("core", "scan") else t["text2"]
        self.text(x0, y + 4, a, "mono", 600, s["pill_type"], col, extra=halo)
        self.text(x0 + wa + 7, y + 4, b, "sans", 800, s["pill_count"], t["text"], extra=halo)

    def legend_line(self, x, y, kind, length=36):
        p = [(x, y), (x + length / 3, y), (x + 2 * length / 3, y), (x + length, y)]
        self.edge(p, kind)


# ---------------------------------------------------------------------------------------------- layouts

WIDE_SIZES = dict(radius=18, pad=20, bubble=17, name=17, count=34, unit=12.5, count_y=90, rule_y=106, props_y=128,
                  prop=12, max_prop_lines=2, ring=15, o_icon=-68, o_icon_size=28, o_label=-35, o_label_size=13,
                  o_count=14, o_count_size=46, o_unit=36, o_props=62, pill_type=11.5, pill_count=12.5, pill_h=25)
COMPACT_SIZES = dict(compact=True, radius=18, pad=20, bubble=20, name=21, count=34, unit=14, prop=14, max_prop_lines=1,
                     ring=12, o_icon=-50, o_icon_size=26, o_label=-21, o_label_size=15, o_count=19, o_count_size=42,
                     o_unit=42, o_props=0, pill_type=14, pill_count=15, pill_h=30)

# Wide layout: three columns, Plant in the middle of the core column.
COLS = {"L": 160, "C": 600, "R": 1040}
ROWS = {1: 228, 2: 494, 3: 760}
KNOWN = {"Recall": ("C", 1), "Plant": ("C", 2), "Product": ("C", 3), "Country": ("R", 1), "BrandFamily": ("R", 2),
         "Brand": ("R", 3), "Source": ("L", 2), "Additive": ("L", 3)}
CARD_W, CARD_H, OVAL_W, OVAL_H = 236, 158, 304, 228

# Tuned routes: (start, end) -> (start side, offset, end side, offset, handle length or None, label mode, label t)
ROUTES = {
    ("Recall", "Plant"): ("bottom", 0, "top", 0, None, "side", 0.5),
    ("Product", "Plant"): ("top", 0, "bottom", 0, None, "side", 0.5),
    ("Recall", "Product"): ("left", 40, "left", -40, 175, "pill", 0.5),
    ("Product", "Country"): ("right", -40, "left", 34, 165, "pill", 0.8),
    ("Recall", "Country"): ("right", -22, "left", -22, None, "pill", 0.5),
    ("Product", "Brand"): ("right", 26, "left", 26, None, "pill", 0.5),
    ("Brand", "BrandFamily"): ("top", 0, "bottom", 0, None, "pill", 0.5),
    ("Product", "Additive"): ("left", 26, "right", 26, None, "pill", 0.5),
    ("Additive", "Source"): ("top", 0, "bottom", 0, None, "pill", 0.5),
}


def edge_kind(a, t, b):
    return "core" if (a, t, b) in CORE else "scan" if (a, t, b) in SCAN else "other"


def caption_text(data, store_name, date):
    types = sorted({t for _, t, _, _ in data["rels"]})
    return (store_name, f": {len(data['labels'])} labels, {len(types)} relationship types, {fmt(data['nodes'])} nodes, "
            f"{fmt(data['relationships'])} relationships. Counts written by ", "scripts/schema_figure.py", f" on {date}.")


def svg_open(fig, w, h, title, desc, animate):
    t = fig.t
    css = fig.f.face_css()
    motion = "@media (prefers-reduced-motion: reduce){.walker{display:none}}" if animate else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-labelledby="t d">\n<title id="t">{esc(title)}</title>\n<desc id="d">{esc(desc)}</desc>\n'
            f'<style>\n{css}\n{motion}\ntext{{font-kerning:normal}}\n</style>\n'
            f'<defs><filter id="sh" x="-8%" y="-8%" width="116%" height="124%"><feDropShadow dx="0" dy="3" stdDeviation="6" '
            f'flood-color="{t["shadow"][0]}" flood-opacity="{t["shadow"][1]}"/></filter></defs>\n'
            f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="22" fill="{t["bg"]}" stroke="{t["frame"]}"/>\n')


def describe(data):
    parts = [f"{lab} ({fmt(c)} nodes)" for lab, c in sorted(data["labels"].items(), key=lambda kv: -kv[1])]
    rels = [f"{a} {t} {b} ({fmt(c)})" for a, t, b, c in data["rels"]]
    return ("Graph schema of the Whopakit Relate store. Labels: " + ", ".join(parts) + ". Relationships: " + ", ".join(rels) +
            ". Highlighted: the core walk Recall AT_PLANT Plant, Product MADE_AT Plant, Recall RECALLS Product; "
            "and the scan path Product HAS_BRAND Brand IN_FAMILY BrandFamily.")


def place_wide(data):
    """Known labels on their cell; new ones on extra rows, each in the free slot nearest the labels it links to."""
    boxes = {}
    for lab in data["labels"]:
        if lab in KNOWN:
            c, r = KNOWN[lab]
            oval = lab == "Plant"
            boxes[lab] = Box(lab, COLS[c], ROWS[r], OVAL_W if oval else CARD_W, OVAL_H if oval else CARD_H, oval)
    names = set(data["labels"]) | {e[0] for e in data["rels"]} | {e[2] for e in data["rels"]}
    extra = [lab for lab in names if lab not in boxes]
    near = {lab: set() for lab in names}
    for a, _, b, _ in data["rels"]:
        if a != b:
            near[a].add(b)
            near[b].add(a)
    extra.sort(key=lambda l: (-len(near[l] & set(boxes)), -data["labels"].get(l, 0), l))
    rows = (len(extra) + 2) // 3
    slots = [(COLS[c], ROWS[3] + 266 * r) for r in range(1, rows + 1) for c in ("C", "L", "R")]
    for lab in extra:
        def cost(slot):
            return sum(math.dist(slot, (boxes[n].cx, boxes[n].cy)) for n in near[lab] if n in boxes) + slot[1] * 0.01
        slot = min(slots, key=cost)
        slots.remove(slot)
        boxes[lab] = Box(lab, slot[0], slot[1], CARD_W, CARD_H)
    return boxes


def samples(p, n=36):
    return [bez(p, (i + 0.5) / n) for i in range(n)]


def inside(box, x, y, m):
    if box.oval:
        return ((x - box.cx) / (box.w / 2 + m)) ** 2 + ((y - box.cy) / (box.h / 2 + m)) ** 2 <= 1
    return abs(x - box.cx) <= box.w / 2 + m and abs(y - box.cy) <= box.h / 2 + m


def rect_free(r, rects, boxes, W, H):
    x0, y0, x1, y1 = r
    if x0 < 8 or x1 > W - 8 or y0 < 8 or y1 > H - 8:
        return False
    if any(x0 < a1 + 5 and x1 > a0 - 5 and y0 < b1 + 5 and y1 > b0 - 5 for a0, b0, a1, b1 in rects):
        return False
    for b in boxes.values():
        nx, ny = min(max(b.cx, x0), x1), min(max(b.cy, y0), y1)  # point of the rect nearest the box centre
        if inside(b, nx, ny, 18 if b.oval else 5):
            return False
    return True


def score_curve(p, boxes, ends, drawn, W, H, bend):
    pts = samples(p)
    hits = sum(1 for x, y in pts for lab, b in boxes.items() if lab not in ends and inside(b, x, y, 12))
    out = sum(1 for x, y in pts if not (8 < x < W - 8 and 8 < y < H - 8))
    close = sum(drawn.get((int(x // 8) + i, int(y // 8) + j), 0) for x, y in pts for i in (-1, 0, 1) for j in (-1, 0, 1))
    return 1000 * (hits + out) + 2 * close + abs(bend) * 0.5


def mark(drawn, p):
    for x, y in samples(p):
        drawn[(int(x // 8), int(y // 8))] = drawn.get((int(x // 8), int(y // 8)), 0) + 1


def auto_route(A, B, nth, boxes, drawn, W, H):
    """For a pair nobody tuned: the gentlest curve that does not cross another card or the frame."""
    dx, dy = B.cx - A.cx, B.cy - A.cy
    d = math.hypot(dx, dy) or 1
    nx, ny = -dy / d, dx / d
    best = None
    bends = (0, 60, -60, 130, -130, 210, -210, 300, -300)
    for b1 in bends:
        for b2 in bends:
            o1, o2 = b1 + 28 * nth, b2 + 28 * nth
            pa, _ = A.toward(A.cx + dx / 3 + nx * o1, A.cy + dy / 3 + ny * o1)
            pb, _ = B.toward(B.cx - dx / 3 + nx * o2, B.cy - dy / 3 + ny * o2)
            ex, ey = pb[0] - pa[0], pb[1] - pa[1]
            p = [pa, (pa[0] + ex / 3 + nx * o1 / 0.75, pa[1] + ey / 3 + ny * o1 / 0.75),
                 (pa[0] + 2 * ex / 3 + nx * o2 / 0.75, pa[1] + 2 * ey / 3 + ny * o2 / 0.75), pb]
            sc = score_curve(p, boxes, (A.label, B.label), drawn, W, H, abs(b1) + abs(b2))
            if best is None or sc < best[0]:
                best = (sc, p)
    return best[1]


def self_loop(A, nth, boxes, drawn, W, H, L=62):
    """A loop on the corner of the card where it crosses nothing."""
    hw, hh = A.w / 2 - 40 - 26 * nth, A.h / 2 - 34 - 18 * nth
    corners = [
        (A.port("right", hh), (L, 0), A.port("bottom", hw), (0, L)),
        (A.port("top", hw), (0, -L), A.port("right", -hh), (L, 0)),
        (A.port("bottom", -hw), (0, L), A.port("left", hh), (-L, 0)),
        (A.port("left", -hh), (-L, 0), A.port("top", -hw), (0, -L)),
    ]
    best = None
    for i, ((pa, _), da, (pb, _), db) in enumerate(corners):
        p = [pa, (pa[0] + da[0], pa[1] + da[1]), (pb[0] + db[0], pb[1] + db[1]), pb]
        sc = score_curve(p, boxes, (A.label,), drawn, W, H, i * 10)
        if best is None or sc < best[0]:
            best = (sc, p)
    return best[1]


def route(boxes, a, b, nth, routes):
    """Tuned cubic for the nth relationship type between a and b, and where its label goes (None: not tuned)."""
    A, B = boxes[a], boxes[b]
    spread = 30 * nth
    spec = routes.get((a, b))
    if spec:
        sa, oa, sb, ob, k, mode, lt = spec
        pa, na = A.port(sa, oa + spread)
        pb, nb = B.port(sb, ob + spread)
        return cubic(pa, na, pb, nb, k), mode, lt
    rev = routes.get((b, a))
    if rev:  # same pair, other direction: run alongside
        sb, ob, sa, oa, k, mode, lt = rev
        pa, na = A.port(sa, oa + 30 + spread)
        pb, nb = B.port(sb, ob + 30 + spread)
        return cubic(pa, na, pb, nb, k), "pill", None
    return None


def walker(fig, paths, s):
    """A small token running the core walk: recall to plant, plant to its products, products to their recalls."""
    t = fig.t
    out = ['<g class="walker">']
    last = len(paths) - 1
    for i, (d, dur) in enumerate(paths):
        begin = f"1.2s;w{last}.end+2.4s" if i == 0 else f"w{i - 1}.end+0.15s"
        out.append(f'<circle r="{s}" fill="{t["spark"]}" stroke="{t["walk"]}" stroke-width="2.6" opacity="0">'
                   f'<animateMotion id="w{i}" path="{d}" dur="{dur}s" begin="{begin}" fill="freeze" '
                   f'calcMode="spline" keyTimes="0;1" keySplines="0.45 0 0.55 1"/>'
                   f'<set attributeName="opacity" to="1" begin="w{i}.begin" end="w{i}.end"/></circle>')
    out.append("</g>")
    fig.add("".join(out))


def plan_edges(fig, data, boxes, routes, s, W, H):
    """Geometry of every arrow and of its label: tuned routes first, then the others around them."""
    items, drawn, rects, seen, pending = [], {}, [], {}, []
    for a, rtype, b, count in data["rels"]:
        if a not in boxes or b not in boxes:
            continue
        nth = seen.get((a, b), 0)
        seen[(a, b)] = nth + 1
        kind = edge_kind(a, rtype, b)
        tuned = route(boxes, a, b, nth, routes) if a != b else None
        if tuned:
            items.append({"p": tuned[0], "mode": tuned[1], "t": tuned[2], "type": rtype, "count": count, "kind": kind,
                          "key": (a, rtype, b)})
            mark(drawn, items[-1]["p"])
        else:
            pending.append((a, rtype, b, count, kind, nth))
    for a, rtype, b, count, kind, nth in pending:
        A, B = boxes[a], boxes[b]
        p = self_loop(A, nth, boxes, drawn, W, H) if a == b else auto_route(A, B, nth, boxes, drawn, W, H)
        items.append({"p": p, "mode": "pill", "t": None, "type": rtype, "count": count, "kind": kind, "key": (a, rtype, b)})
        mark(drawn, p)
    ph = s["pill_h"]
    for it in items:  # labels with a tuned place first, so the others avoid them
        if it["t"] is None:
            continue
        x, y = bez(it["p"], it["t"])
        if it["mode"] == "side":
            w = fig.label_width(it["type"], it["count"], s)
            it["at"] = (x + 14, y)
            rects.append((x + 14, y - 10, x + 14 + w, y + 9))
        else:
            w = fig.label_width(it["type"], it["count"], s) + 22
            it["at"] = (x, y)
            rects.append((x - w / 2, y - ph / 2, x + w / 2, y + ph / 2))
    for it in items:
        if it["t"] is not None:
            continue
        w = fig.label_width(it["type"], it["count"], s) + 22
        for t in (0.5, 0.42, 0.58, 0.34, 0.66, 0.26, 0.74, 0.18, 0.82):
            x, y = bez(it["p"], t)
            r = (x - w / 2, y - ph / 2, x + w / 2, y + ph / 2)
            if rect_free(r, rects, boxes, W, H):
                break
        else:
            x, y = bez(it["p"], 0.5)
            r = (x - w / 2, y - ph / 2, x + w / 2, y + ph / 2)
        it["at"] = (x, y)
        rects.append(r)
    return items


def emit_edges(fig, items, s):
    for it in items:
        fig.edge(it["p"], it["kind"])
    for it in items:
        x, y = it["at"]
        if it["mode"] == "side":
            fig.side_label(x, y, it["type"], it["count"], it["kind"], s)
        else:
            fig.pill(x, y, it["type"], it["count"], it["kind"], s)


def node_layer(fig, data, boxes, s):
    for lab, box in boxes.items():
        props, more = shown_props(lab, data["props"].get(lab, []))
        count = data["labels"].get(lab, 0)
        if box.oval:
            fig.oval(box, lab, count, props, more, s)
        else:
            fig.card(box, lab, count, props, more, s)


def legend(fig, x, y, s, row=False):
    t = fig.t
    items = [("core", "Core walk", "a recall, its plant, the plant's other products, their own recalls"),
             ("scan", "Scan path", "barcode, brand, brand family"),
             ("other", "Other relationships", "")]
    if row:  # one line, for the compact figure
        xx = x
        for kind, name, _ in items:
            fig.legend_line(xx, y - 5, kind, 30)
            fig.text(xx + 40, y, name, "sans", 700, s["unit"], t["text"])
            xx += 40 + fig.f.width(name, "sans", 700, s["unit"]) + 26
        return
    yy = y
    for kind, name, sub in items:
        fig.legend_line(x, yy - 5, kind, 34)
        fig.text(x + 46, yy, name, "sans", 800, 13.5, t["text"])
        if sub:
            for i, line in enumerate(wrap(fig.f, sub.split(), "sans", 400, 12.5, 190)):
                fig.text(x + 46, yy + 18 + i * 16, line, "sans", 400, 12.5, t["text2"])
            yy += 18 + 16 * len(wrap(fig.f, sub.split(), "sans", 400, 12.5, 190)) + 14
        else:
            yy += 30


def caption(fig, x, y, data, store_name, date, maxw, size):
    t, f = fig.t, fig.f
    a, b, c, d = caption_text(data, store_name, date)
    pieces = [(a, "mono", 400), (b, "sans", 400), (c, "mono", 400), (d, "sans", 400)]
    # split into words keeping their font, then wrap
    words, prev_space = [], True
    for s, fam, wt in pieces:
        for i, w in enumerate(s.split(" ")):
            if w:
                words.append([w, fam, wt, i == 0 and not prev_space])
        prev_space = s.endswith(" ")
    lines, cur, curw = [], [], 0.0
    space = f.width(" ", "sans", 400, size)
    for w, fam, wt, glue in words:
        ww = f.width(w, fam, wt, size * (0.93 if fam == "mono" else 1))
        add = ww + (0 if (glue or not cur) else space)
        if cur and curw + add > maxw and not glue:
            lines.append(cur)
            cur, curw = [], 0.0
            add = ww
        cur.append((w, fam, wt, glue and bool(cur)))
        curw += add
    if cur:
        lines.append(cur)
    for i, line in enumerate(lines):
        spans = []
        for j, (w, fam, wt, glue) in enumerate(line):
            sz = size * (0.93 if fam == "mono" else 1)
            col = t["text"] if fam == "mono" else t["text2"]
            if j and not glue:  # the space between words always in the text face
                spans.append(f'<tspan font-family="{f.family("sans")}" font-size="{size:.1f}"> </tspan>')
            spans.append(f'<tspan font-family="{f.family(fam)}" font-size="{sz:.1f}" fill="{col}">{esc(w)}</tspan>')
        fig.add(f'<text x="{x:.1f}" y="{y + i * size * 1.5:.1f}" font-weight="400" xml:space="preserve">{"".join(spans)}</text>')
    return len(lines)


CREDITS = "Data: Open Food Facts (ODbL), official recall notices and lists of approved plants. Sources and licences: DATA.md."
TITLE = "Whopakit's graph, read from the store"


def render_wide(data, theme, store_name, date, animate):
    fonts = Fonts()
    fig = Figure(fonts, theme)
    t, s = fig.t, WIDE_SIZES
    W = 1200
    boxes = place_wide(data)
    bottom = max(b.cy + b.h / 2 for b in boxes.values())
    items = plan_edges(fig, data, boxes, ROUTES, s, W, bottom + 70)
    for it in items:
        bottom = max([bottom] + [y + 4 for _, y in samples(it["p"])] + [it["at"][1] + s["pill_h"] / 2])
    H = int(bottom + 104)
    fig.add(svg_open(fig, W, H, TITLE, describe(data), animate))
    # header: title on the left, how to read it on the right
    fig.text(44, 58, "GRAPH SCHEMA · ONE RELATE FILE", "mono", 600, 12, t["text2"], ls=2.2)
    fig.text(42, 100, TITLE, "serif", 700, 36, t["text"])
    intro = ("Each card is a node label and each arrow a relationship type, with the counts the file holds today. "
             "The plant is the hub: the oval mark printed on a pack names it, and so does a recall notice.")
    for i, line in enumerate(wrap(fonts, intro.split(), "sans", 400, 14, 408)):
        fig.text(750, 54 + i * 21, line, "sans", 400, 14, t["text2"])
    # legend in the free cell left of the first row
    legend(fig, COLS["L"] - CARD_W / 2, ROWS[1] - 52, s)
    emit_edges(fig, items, s)
    node_layer(fig, data, boxes, s)
    core = {it["key"]: it["p"] for it in items if it["kind"] == "core"}
    if animate and all(k in core for k in CORE):
        walker(fig, [(path_d(core[("Recall", "AT_PLANT", "Plant")]), 1.1),
                     (path_d(reverse(core[("Product", "MADE_AT", "Plant")])), 1.1),
                     (path_d(reverse(core[("Recall", "RECALLS", "Product")])), 2.2)], 6)
    n = caption(fig, 44, H - 52, data, store_name, date, W - 88, 14)
    fig.text(44, H - 52 + n * 21, CREDITS, "sans", 400, 12.5, t["text2"])
    fig.add("</svg>\n")
    return "\n".join(fig.parts)


# Compact layout: one column of cards, short arrows between neighbours, longer ones in lanes on the right.
COMPACT_ORDER = ["Recall", "Plant", "Product", "Brand", "BrandFamily", "Country", "Additive", "Source"]


def render_compact(data, theme, store_name, date, animate):
    fonts = Fonts()
    fig = Figure(fonts, theme)
    t, s = fig.t, COMPACT_SIZES
    W, X0, CW, CH, GAP, OW, OH = 600, 26, 372, 84, 60, 296, 170
    order = [l for l in COMPACT_ORDER if l in data["labels"]]
    order += [l for l in sorted(data["labels"], key=lambda l: -data["labels"][l]) if l not in order]
    for a, _, b, _ in data["rels"]:
        for lab in (a, b):
            if lab not in order:
                order.append(lab)
    boxes, y = {}, 214
    for lab in order:
        oval = lab == "Plant"
        h = OH if oval else CH
        boxes[lab] = Box(lab, X0 + CW / 2, y + h / 2, OW if oval else CW, h, oval)
        y += h + GAP
    bottom = y - GAP
    idx = {lab: i for i, lab in enumerate(order)}
    # arrows between cards that are not neighbours run in lanes on the right; shortest spans nearest the cards
    long = sorted((e for e in data["rels"] if e[0] == e[2] or abs(idx[e[0]] - idx[e[2]]) > 1),
                  key=lambda e: abs(idx[e[0]] - idx[e[2]]))
    lanes, lane_of = [], {}
    for e in long:
        lo, hi = sorted((idx[e[0]], idx[e[2]]))
        for li, occ in enumerate(lanes):
            if all(hi <= o_lo or lo >= o_hi for o_lo, o_hi in occ):
                occ.append((lo, hi))
                lane_of[e] = li
                break
        else:
            lanes.append([(lo, hi)])
            lane_of[e] = len(lanes) - 1
    # ports on the right side of each box, ordered by where the other end is
    ends, port_off = {}, {}
    for e in long:
        ends.setdefault(e[0], []).append((idx[e[2]], lane_of[e], e, "a"))
        ends.setdefault(e[2], []).append((idx[e[0]], lane_of[e], e, "b"))
    for lab, lst in ends.items():
        lst.sort(key=lambda x: (x[0], x[1]))
        n, span = len(lst), min(boxes[lab].h - 44, 22 * (len(lst) - 1))
        for i, (_, _, e, side) in enumerate(lst):
            port_off[(e, side)] = -span / 2 + (span / (n - 1) * i if n > 1 else 0)
    right = X0 + CW
    lane_x = [right + 26 + 22 * i for i in range(len(lanes))]

    H = int(bottom + 205)
    fig.add(svg_open(fig, W, H, TITLE, describe(data), animate))
    fig.text(28, 50, "GRAPH SCHEMA · ONE RELATE FILE", "mono", 600, 14, t["text2"], ls=2.2)
    fig.text(26, 94, "Whopakit's graph,", "serif", 700, 36, t["text"])
    fig.text(26, 136, "read from the store", "serif", 700, 36, t["text"])
    legend(fig, 28, 180, s, row=True)

    labels, core, seen, walk = [], {}, {}, {}
    alen = {k: Figure.arrow_len(k)[0] for k in ("core", "scan", "other")}
    for e in data["rels"]:
        a, rtype, b, count = e
        kind = edge_kind(a, rtype, b)
        nth = seen.get((a, b), 0)
        seen[(a, b)] = nth + 1
        A, B = boxes[a], boxes[b]
        if e in lane_of:  # a lane on the right; a self loop is a lane that comes back to its own card
            (xa, ya), _ = A.port("right", port_off[(e, "a")])
            (xb, yb), _ = B.port("right", port_off[(e, "b")])
            lx, r = lane_x[lane_of[e]], min(12, abs(yb - ya) / 2)
            sg = 1 if yb > ya else -1
            def lane(x1, y1, x2, y2, end_short=0.0):
                g = 1 if y2 > y1 else -1
                return (f"M{x1:.1f} {y1:.1f}H{lx - r:.1f}Q{lx:.1f} {y1:.1f} {lx:.1f} {y1 + g * r:.1f}V{y2 - g * r:.1f}"
                        f"Q{lx:.1f} {y2:.1f} {lx - r:.1f} {y2:.1f}H{x2 + end_short:.1f}")
            fig.edge_d(lane(xa, ya, xb, yb, alen[kind] * 0.8), (xb, yb), (-1, 0), kind)
            labels.append(("lane", lx, (ya + yb) / 2, rtype, count, kind, (min(ya, yb), max(ya, yb))))
            walk[(a, rtype, b)] = lane(xb, yb, xa, ya)
        else:  # neighbours: a short vertical arrow, its label beside it
            down = idx[b] > idx[a]
            both = (b, a) in seen or seen[(a, b)] > 1
            off = (-70 + 140 * (nth % 2)) if both else 0
            pa, na = A.port("bottom" if down else "top", off)
            pb, nb = B.port("top" if down else "bottom", off)
            p = cubic(pa, na, pb, nb)
            fig.edge(p, kind)
            x, y = bez(p, 0.5)
            labels.append(("side", x, y, rtype, count, kind, None))
            walk[(a, rtype, b)] = path_d(reverse(p)) if (a, rtype, b) == ("Product", "MADE_AT", "Plant") else path_d(p)
    placed = []
    # side labels first, then lane labels from the shortest lane (fewest places) to the longest
    for mode, x, y, rtype, count, kind, span in sorted(labels, key=lambda l: (l[0] != "side", l[6][1] - l[6][0] if l[6] else 0)):
        if mode == "side":
            fig.side_label(x + 16, y, rtype, count, kind, s)
            continue
        pw = fig.label_width(rtype, count, s) + 22
        cx = min(W - 10 - pw / 2, max(x, right + 12 + pw / 2))
        # the free place on this lane nearest its middle; anywhere free if the lane is full
        lo, hi = span if span else (y - 40, y + 40)
        lo, hi = lo + s["pill_h"] / 2 + 2, hi - s["pill_h"] / 2 - 2
        mid = (lo + hi) / 2
        cands = sorted((lo + i * 6 for i in range(int(max(0, hi - lo) // 6) + 1)), key=lambda v: abs(v - mid))
        cands += sorted(range(214, int(bottom), 6), key=lambda v: abs(v - mid))
        for y in cands:
            if all(abs(y - py) > s["pill_h"] + 5 or abs(cx - px) > (pw + pwo) / 2 + 5 for px, py, pwo in placed):
                break
        placed.append((cx, y, pw))
        fig.pill(cx, y, rtype, count, kind, s)
    node_layer(fig, data, boxes, s)
    if animate and all(k in walk for k in CORE):
        walker(fig, [(walk[("Recall", "AT_PLANT", "Plant")], 0.9), (walk[("Product", "MADE_AT", "Plant")], 0.9),
                     (walk[("Recall", "RECALLS", "Product")], 2.0)], 7)
    n = caption(fig, 28, bottom + 62, data, store_name, date, W - 56, 16)
    for i, line in enumerate(wrap(fonts, CREDITS.split(), "sans", 400, 14, W - 56)):
        fig.text(28, bottom + 62 + n * 24 + 6 + i * 20, line, "sans", 400, 14, t["text2"])
    fig.add("</svg>\n")
    return "\n".join(fig.parts)


# ---------------------------------------------------------------------------------------------- main


def check_text(svg, name):
    bad = [c for c in (chr(0x2013), chr(0x2014)) if c in svg]
    if bad:
        sys.exit(f"{name}: long dash in the figure text, fix the source")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("store", nargs="?", help="the .rl store to read (read-only)")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs"))
    ap.add_argument("--store-name", help="path shown in the caption (default: store/<file name>)")
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--no-animation", action="store_true")
    ap.add_argument("--save-json", help="also write what was read from the store to this file")
    ap.add_argument("--from-json", help="render from a file written by --save-json instead of a store")
    args = ap.parse_args()
    if args.from_json:
        with open(args.from_json) as fh:
            data = json.load(fh)
    elif args.store:
        data = read_store(args.store)
    else:
        ap.error("give a store, or --from-json")
    if args.save_json:
        with open(args.save_json, "w") as fh:
            json.dump(data, fh, indent=1)
    data["rels"] = [tuple(r) for r in data["rels"]]
    name = args.store_name or ("store/" + os.path.basename(args.store or data.get("store", "store.rl")))
    os.makedirs(args.out, exist_ok=True)
    out = {
        "graph-schema.svg": render_wide(data, "light", name, args.date, not args.no_animation),
        "graph-schema-dark.svg": render_wide(data, "dark", name, args.date, not args.no_animation),
        "graph-schema-compact.svg": render_compact(data, "light", name, args.date, not args.no_animation),
        "graph-schema-compact-dark.svg": render_compact(data, "dark", name, args.date, not args.no_animation),
    }
    for fname, svg in out.items():
        check_text(svg, fname)
        with open(os.path.join(args.out, fname), "w", encoding="utf-8") as fh:
            fh.write(svg)
    types = sorted({t for _, t, _, _ in data["rels"]})
    print(f"{name}: {len(data['labels'])} labels, {len(types)} relationship types, {fmt(data['nodes'])} nodes, "
          f"{fmt(data['relationships'])} relationships")
    for fname in out:
        print(f"  {os.path.join(args.out, fname)} ({os.path.getsize(os.path.join(args.out, fname)) // 1024} KB)")


if __name__ == "__main__":
    main()
