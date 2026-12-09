"""README screenshots of a running Whopakit app, 1440 px wide, cropped to the useful part, each under 400 KB.

Usage: python scripts/screenshots.py [base_url] [out_dir]
Default base_url: http://127.0.0.1:8000 (the app started with ./run.sh).
Output: docs/screenshots/*.png and cascade.gif (a cascade replayed day by day), overwritten.
Needs Playwright for Python and Pillow:
    pip install playwright pillow && playwright install chromium
The agent view replays a recorded run (the Replay button): no live model is called, /api/agent/ask is blocked.
"""
import io, os, sys, time
from PIL import Image
from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "docs", "screenshots")
W, MAX_BYTES, PAD = 1440, 400_000, 28

# name, path, selector to wait for, selector to frame (None: top of the page),
# height of the crop (None: the framed element plus a margin), action
VIEWS = [
    ("home", "/?lang=en", ".hero", None, 900, None),
    ("recall-17265", "/?lang=en#/recall/17265", ".rhero", None, 990, None),
    ("recall-17265-graph", "/?lang=en#/recall/17265", "section.card.net", "section.card.net", None, None),
    ("why-17265-3760074963249", "/?lang=en#/why/17265/3760074963249", "main", None, 1160, None),
    ("recall-23907-allergens", "/?lang=en#/recall/23907", ".algcard", ".algcard", None, None),
    ("plant-FR-25-155-001-scores", "/?lang=en#/plant/FR-25-155-001", ".pscores", ".pscores", None, None),
    ("who-makes-it", "/?lang=en#/plants", "main", None, 900, None),
    ("product-3760074963249", "/?lang=en#/product/3760074963249", ".pv-top", None, 1250, "product"),
    ("assortment-17265", "/?lang=en#/assortment?recall=17265", "#asform", "#asform", 1300, "assortment"),
    ("galaxy", "/static/galaxy/index.html?lang=en#focus=nestle", "canvas", None, 900, "galaxy"),
    ("agent", "/static/agent/index.html?lang=en", "#replaybtn", None, 1300, "replay"),
    ("recall-17265-de", "/?lang=de#/recall/17265", ".rhero", None, 900, None),
]


def save(png_bytes, box, path):
    """Crop to box, then keep the PNG under MAX_BYTES (lossless first, then a 256 colour palette)."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB").crop(box)
    for mode in ("rgb", "palette"):
        im = img if mode == "rgb" else img.quantize(colors=256, method=Image.Quantize.MEDIANCUT,
                                                     dither=Image.Dither.FLOYDSTEINBERG)
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        if buf.tell() <= MAX_BYTES or mode == "palette":
            break
    while buf.tell() > MAX_BYTES and img.height > 500:  # last resort: a shorter crop
        img = img.crop((0, 0, img.width, int(img.height * 0.9)))
        buf = io.BytesIO()
        img.quantize(colors=256, method=Image.Quantize.MEDIANCUT).save(buf, "PNG", optimize=True)
    open(path, "wb").write(buf.getvalue())
    return img.size, buf.tell()


def cascade_gif(browser, plant="FR-79-299-001", width=960):
    """A real cascade, one frame per day: the brands of the plant turn red as their notices come out."""
    ctx = browser.new_context(viewport={"width": W, "height": 860}, device_scale_factor=1, locale="en-US")
    page = ctx.new_page()
    page.goto(f"{BASE}/?lang=en#/cascade/{plant}", wait_until="networkidle", timeout=90_000)
    page.wait_for_selector(".fday", state="visible", timeout=60_000)
    time.sleep(2.5)
    page.evaluate("""() => { const r = document.querySelector('section.card.net').getBoundingClientRect();
                             window.scrollTo(0, r.top + window.scrollY - 84); }""")
    days = page.locator(".fday")
    time.sleep(0.5)
    frames = [Image.open(io.BytesIO(page.screenshot())).convert("RGB")]  # before the first notice
    for i in range(days.count()):  # the same as pressing Play, but every day gets its frame
        days.nth(i).click()
        time.sleep(0.5)
        frames.append(Image.open(io.BytesIO(page.screenshot())).convert("RGB"))
    ctx.close()
    h = int(frames[0].height * width / frames[0].width)
    small = [f.resize((width, h), Image.LANCZOS) for f in frames]
    both = Image.new("RGB", (width, 2 * h))
    both.paste(small[0], (0, 0)); both.paste(small[-1], (0, h))
    ref = both.quantize(colors=256, method=Image.Quantize.MEDIANCUT)  # one palette: unchanged pixels stay equal
    pal = [f.quantize(palette=ref, dither=Image.Dither.NONE) for f in small]
    path = os.path.join(OUT, "cascade.gif")
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=[1800] + [700] * (len(pal) - 2) + [3000], loop=0,
                optimize=True, disposal=1)
    print(f"cascade.gif  {width}x{h}  {len(pal)} frames  {os.path.getsize(path) // 1024} KB")


def main():
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--ignore-gpu-blocklist"])
        cascade_gif(browser)
        for name, path, wait_sel, frame_sel, height, action in VIEWS:
            ctx = browser.new_context(viewport={"width": W, "height": 900}, device_scale_factor=1, locale="en-US")
            page = ctx.new_page()
            page.route("**/api/agent/ask", lambda route: route.abort())  # never start a live agent run
            # the product and range pages keep a connection open (live images, scanner): wait for "load" there
            page.goto(BASE + path, wait_until="load" if action in ("product", "assortment") else "networkidle", timeout=90_000)
            page.wait_for_selector(wait_sel, state="visible", timeout=60_000)
            if action == "galaxy":
                time.sleep(6)  # let the layout settle and the logos load
            elif action == "product":
                time.sleep(4)  # sections fill in as their queries answer
            elif action == "assortment":
                page.click("#as-demo")
                page.click("#asform [type=submit]")
                page.wait_for_selector("#as-out .as-tab", state="visible", timeout=90_000)
                time.sleep(1.5)
            elif action == "replay":
                page.click("#replaybtn")
                page.wait_for_function("!document.querySelector('#replaybtn').disabled", timeout=180_000)
                time.sleep(1)
            else:
                page.wait_for_load_state("networkidle")
                time.sleep(2.5)  # entry animations
            page.evaluate("window.scrollTo({top: 0, behavior: 'instant'})")
            time.sleep(0.8)  # let a smooth scroll and the sticky header settle
            shot = page.screenshot(full_page=True, animations="disabled")
            full_h = Image.open(io.BytesIO(shot)).height
            if frame_sel:
                top, h = page.eval_on_selector(
                    frame_sel, "e => { const r = e.getBoundingClientRect(); return [r.top + window.scrollY, r.height]; }")
                y0 = max(0, int(top) - PAD)
                y1 = y0 + height if height else int(top + h) + PAD
            else:
                y0, y1 = 0, height
            size, n = save(shot, (0, y0, W, min(full_h, y1)), os.path.join(OUT, name + ".png"))
            print(f"{name}.png  {size[0]}x{size[1]}  {n // 1024} KB")
            ctx.close()
        browser.close()


if __name__ == "__main__":
    main()
