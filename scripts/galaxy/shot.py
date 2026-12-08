"""Screenshot the galaxy page (local only). Usage: python3 shot.py <out_dir> [hash ...]"""
import sys, os
from playwright.sync_api import sync_playwright
out = sys.argv[1]
hashes = sys.argv[2:] or [""]
os.makedirs(out, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    for i, h in enumerate(hashes):
        mobile = h.startswith("m:")
        h2 = h[2:] if mobile else h
        ctx = b.new_context(viewport={"width": 390, "height": 844} if mobile else {"width": 1512, "height": 900},
                            device_scale_factor=2 if not mobile else 2)
        pg = ctx.new_page()
        logs = []
        pg.on("console", lambda m: logs.append(f"{m.type}: {m.text}"))
        pg.on("pageerror", lambda e: logs.append(f"pageerror: {e}"))
        pg.goto("http://127.0.0.1:3063/galaxy/index.html" + ("#" + h2 if h2 else ""), wait_until="networkidle")
        pg.wait_for_timeout(7000)
        name = os.path.join(out, f"galaxy-{i}-{(h2 or 'home').replace('=', '-').replace('&', '_')}{'-mobile' if mobile else ''}.png")
        pg.screenshot(path=name)
        print(name, logs[:8])
        ctx.close()
    b.close()
