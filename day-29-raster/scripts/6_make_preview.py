"""Step 6 · Gallery preview, 1600 x 900, no text (the gallery card carries the title).

The same corner of France twice, side by side: south-west France from the Landes
coast to the Mediterranean. Left: the official 28 km footprint as raw ERA5 pixels.
Right: the 1.5 km downscaled footprint with its 90 (white) and 120 km/h (yellow) lines.

Run:  python 6_make_preview.py
Writes: output/preview.png
"""
import os

from PIL import Image, ImageDraw

import style

HERE = os.path.dirname(os.path.abspath(__file__))
REGION = (190, 560, 190 + 480, 560 + 540)     # video pixels: Arcachon to Perpignan, 480 x 540 (8:9)
HALF = (800, 900)                             # each half of the 1600 x 900 preview


def panel(field, opacity, lines):
    """One half: a gust field over the dark relief, cropped to REGION and enlarged."""
    im = style.to_image(style.paint(style.base.copy(), field, opacity), scrim=False)
    style.draw_borders(im, scrim=False)
    if lines:
        style.draw_contours(im, 1.0)
    # nearest neighbour keeps the 28 km cells crisp; Lanczos for the smooth field
    resample = Image.NEAREST if not lines else Image.LANCZOS
    return im.crop(REGION).resize(HALF, resample)


left = panel(style.footprint_28km, style.OPACITY_ERA5, lines=False)
right = panel(style.footprint_1km5, style.OPACITY_FRANCE, lines=True)

preview = Image.new("RGBA", (1600, 900))
preview.paste(left, (0, 0))
preview.paste(right, (800, 0))
ImageDraw.Draw(preview).line([800, 0, 800, 900], fill=(236, 236, 241, 220), width=3)

os.makedirs(os.path.join(HERE, "output"), exist_ok=True)
preview.convert("RGB").save(os.path.join(HERE, "output", "preview.png"))
print(preview.size)
