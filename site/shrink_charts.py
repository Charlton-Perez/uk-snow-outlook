# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""Shrink official ECMWF chart PNGs to 1000 px-wide WebP so the page can preload all of them.

  uv run site/shrink_charts.py public/img/official_snow_*.png

Each 2000x1800 PNG (~880 KB) becomes ~65 KB. The whole chart is kept (title, legend, ECMWF credit);
it is only resized. Writes <name>.webp next to each PNG and deletes the PNG.
"""
import os
import sys

from PIL import Image

WIDTH = 1000

for p in sys.argv[1:]:
    with Image.open(p) as im:
        im = im.convert("RGB")
        if im.width > WIDTH:
            im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
        im.save(os.path.splitext(p)[0] + ".webp", "WEBP", quality=80, method=6)
    os.remove(p)
print(f"shrank {len(sys.argv) - 1} official charts to WebP")
