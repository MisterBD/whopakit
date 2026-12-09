"""Desktop icons from static/assets/app-icon-512.png (run once, the results are committed in desktop/icons/).

    python desktop/make_icons.py      needs Pillow

whopakit.ico: Windows (16 to 256 px). whopakit.icns: macOS, drawn at 80 % with a transparent margin like the
system's own icons. Linux uses static/assets/app-icon-512.png directly (window icon).
"""
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "static", "assets", "app-icon-512.png")
OUT = os.path.join(ROOT, "desktop", "icons")

src = Image.open(SRC).convert("RGBA")
os.makedirs(OUT, exist_ok=True)
src.save(os.path.join(OUT, "whopakit.ico"), sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
canvas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
inner = src.resize((824, 824), Image.LANCZOS)  # Apple's grid: 824 px of artwork in a 1024 px icon
canvas.paste(inner, (100, 100), inner)
canvas.save(os.path.join(OUT, "whopakit.icns"))
for n in sorted(os.listdir(OUT)):
    print(n, os.path.getsize(os.path.join(OUT, n)), "bytes")
