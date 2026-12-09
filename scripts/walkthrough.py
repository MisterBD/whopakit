"""The README walkthrough: scan a barcode, see the recall, the plant behind the pack, its sister products with brand logos,
the plant as a graph, and the Cypher behind it. About 15 seconds, one caption per step, written as an animated GIF.

Usage: python scripts/walkthrough.py [base_url] [out_path]
Default base_url: http://127.0.0.1:8000 (the app started with ./run.sh). Default out_path: docs/screenshots/walkthrough.gif.
Needs Playwright for Python and Pillow:
    pip install playwright pillow && playwright install chromium
The captions are drawn in the page itself (a fixed band, with the app's own fonts), so each frame is one plain screenshot.
"""
import io, os, sys, time
from PIL import Image
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "docs", "screenshots", "walkthrough.gif")
W, H = 1100, 820          # 1100 px: the whole menu fits on one line
OUT_W = 960               # width of the GIF
BARCODE, RECALL = "3760074963249", "17265"
STEPS = 6

CAPTION_JS = """([n, total, title, sub]) => {
  if (!document.getElementById('wk-style')) {
    const st = document.createElement('style'); st.id = 'wk-style';
    st.textContent = `#wk-cap{position:fixed;left:0;right:0;bottom:0;z-index:2147483647;display:flex;align-items:center;gap:18px;
      padding:14px 30px 15px;background:#2F3A2F;color:#EEF2EA;font-family:'Nunito Sans',system-ui,sans-serif;
      box-shadow:0 -8px 24px rgba(47,58,47,.18)}
      #wk-cap .n{flex:none;width:44px;height:44px;border-radius:50%;background:#8FB08F;color:#2F3A2F;display:grid;place-items:center;
      font:800 22px/1 Fraunces,Georgia,serif;font-variation-settings:"SOFT" 100,"WONK" 1}
      #wk-cap .t{font:800 23px/1.15 Fraunces,Georgia,serif;font-variation-settings:"SOFT" 100,"WONK" 1;letter-spacing:.1px}
      #wk-cap .s{margin-top:4px;font:600 15.5px/1.3 'Nunito Sans',system-ui,sans-serif;color:#B9D3B4}
      #wk-cap .dots{margin-left:auto;display:flex;gap:7px;flex:none}
      #wk-cap .dots i{width:9px;height:9px;border-radius:50%;border:2px solid #8FB08F}
      #wk-cap .dots i.on{background:#8FB08F}`;
    document.head.appendChild(st);
  }
  let el = document.getElementById('wk-cap');
  if (!el) { el = document.createElement('div'); el.id = 'wk-cap'; document.body.appendChild(el); }
  const dots = Array.from({length: total}, (_, i) => `<i class="${i < n ? 'on' : ''}"></i>`).join('');
  el.innerHTML = `<b class="n">${n}</b><div><div class="t">${title}</div><div class="s">${sub}</div></div><div class="dots">${dots}</div>`;
}"""

# scroll so that an element sits just under the sticky menu (68 px high); instant, the app scrolls smoothly otherwise
SCROLL_TO_JS = """([sel, gap]) => { const e = document.querySelector(sel); if (!e) return false;
  window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - gap, behavior: 'instant'}); return true; }"""

# open the "Cypher sent to Relate" terminal, bring it under the menu and scroll it to the query that contains `needle`
CYPHER_JS = """(needle) => { const d = document.querySelector('details.term'); if (!d) return 0; d.open = true;
  const pre = d.querySelector('pre');
  const heads = [...pre.querySelectorAll('span.cm')].filter(s => /\\d+\\D+\\d+/.test(s.textContent) && !/row/.test(s.textContent));
  for (let i = 0; i < heads.length; i++) {
    const r = document.createRange(); r.setStartBefore(heads[i]);
    if (heads[i + 1]) r.setEndBefore(heads[i + 1]); else r.setEndAfter(pre.lastChild);
    if (r.toString().includes(needle)) {
      window.scrollTo({top: d.getBoundingClientRect().top + window.scrollY - 84, behavior: 'instant'});
      const off = heads[i].getBoundingClientRect().top - pre.getBoundingClientRect().top + pre.scrollTop;
      pre.scrollTo({top: off - 14, behavior: 'instant'});  // the terminal scrolls inside itself
      return i + 1; }
  }
  return -1; }"""


def shot(page):
    return Image.open(io.BytesIO(page.screenshot())).convert("RGB")


def caption(page, n, title, sub):
    page.evaluate(CAPTION_JS, [n, STEPS, title, sub])
    time.sleep(0.35)


def main():
    frames = []  # (image, milliseconds)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1, locale="en-US")
        # graph cards in brand logos mode
        ctx.add_init_script("try { localStorage.setItem('sp-netmode', 'brands'); } catch (e) {}")
        page = ctx.new_page()

        # 1. the scanner (no camera in a headless browser: the digits are typed, as a shopper can do too)
        page.goto(f"{BASE}/?lang=en#/", wait_until="networkidle", timeout=90_000)
        time.sleep(2.5)
        page.evaluate("window.SPScan.open('type')")
        time.sleep(0.6)
        caption(page, 1, "Scan a food barcode", "On a phone the camera reads it. Here, a Morbier cheese sold by Lidl.")
        for part, ms in (("3760", 350), ("07496", 350), ("3249", 1300)):
            page.keyboard.type(part, delay=15)
            time.sleep(0.25)
            frames.append((shot(page), ms))

        # 2. the product page: the recall verdict
        page.keyboard.press("Enter")
        page.wait_for_selector(".verdict", state="visible", timeout=60_000)
        page.wait_for_load_state("networkidle")
        time.sleep(2.5)
        page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
        caption(page, 2, "Is it recalled? Yes, twice.",
                "Official French recall notices, February 2025, with the lots and dates to compare with your pack.")
        frames.append((shot(page), 2400))

        # 3. the plant: the oval health mark on the pack, and the plant's official name
        page.evaluate(SCROLL_TO_JS, [".pv-prod", 92])
        caption(page, 3, "Who packed it? The oval mark on the pack says.",
                "FR 25.155.001 CE is an EU approved plant: its official name and town come from the national list.")
        frames.append((shot(page), 2400))

        # 4. sister products, with their brand logos
        page.evaluate(SCROLL_TO_JS, [".pv-sec", 84])
        time.sleep(1.2)  # product images
        caption(page, 4, "Same plant, other brands: its sister products.",
                "141 other products come out of this plant. The ones with a recall of their own come first.")
        frames.append((shot(page), 2600))

        # 5. the plant as a graph, brand logos around it, seen from the first Morbier recall of this plant
        page.goto(f"{BASE}/?lang=en#/recall/{RECALL}", wait_until="networkidle", timeout=90_000)
        page.wait_for_selector("section.card.net canvas", timeout=60_000)
        time.sleep(4)
        page.evaluate(SCROLL_TO_JS, ["section.card.net", 76])
        time.sleep(1.5)
        caption(page, 5, "One graph: the plant in the middle, the brands around it.",
                "Red rings: brands with their own recall, before (solid) or after (dashed) this Morbier recall.")
        frames.append((shot(page), 2900))

        # 6. the Cypher behind this graph: the same recall page, its "Cypher sent to Relate" terminal
        found = page.evaluate(CYPHER_JS, "<-[:MADE_AT]-(other:Product)")
        if found <= 0:
            raise SystemExit("the sister products query was not found in the Cypher terminal")
        time.sleep(0.6)
        caption(page, 6, "Every answer comes with its Cypher.",
                "Here: recall, plant, sister products, as one path query on a single Relate file.")
        frames.append((shot(page), 2600))
        browser.close()

    if os.environ.get("WK_FRAMES"):  # optional: keep the full-size frames to look at them
        for i, (im, _) in enumerate(frames):
            im.save(os.path.join(os.environ["WK_FRAMES"], f"frame-{i:02d}.png"))
    h = round(H * OUT_W / W)
    small = [(im.resize((OUT_W, h), Image.LANCZOS), ms) for im, ms in frames]
    # one palette per frame (octree, dithered): the photos keep their colours, and the file stays well under 3 MB
    pal = [im.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG) for im, _ in small]
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    pal[0].save(OUT, save_all=True, append_images=pal[1:], duration=[ms for _, ms in small], loop=0, optimize=True, disposal=1)
    total = sum(ms for _, ms in small) / 1000
    print(f"{OUT}: {len(pal)} frames, {total:.1f} s, {os.path.getsize(OUT) / 1e6:.2f} MB, {OUT_W}x{h}")


if __name__ == "__main__":
    main()
