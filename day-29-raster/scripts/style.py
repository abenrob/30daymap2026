"""Shared look for the video (step 5) and the gallery preview (step 6).

Same visual language as Days 24 and 26: dark multi-directional relief, the
Velographs "polar" colour ramp, IBM Plex type, soft text shadows.
Loads data/render_grid.npz (step 4) once, on import.
"""
import os
import pickle

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage
from skimage import measure

from grid import WIDTH as W, HEIGHT as H

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

grid = np.load(os.path.join(DATA, "render_grid.npz"))
gust = grid["gust"]                                  # (72, H, W) km/h, hourly
footprint_28km = grid["footprint_28km"]
footprint_1km5 = grid["footprint_1km5"]
france, land, shade, in_era5_box = grid["france"], grid["land"], grid["shade"], grid["in_era5_box"]
outlines = pickle.load(open(os.path.join(DATA, "outlines.pkl"), "rb"))

# ---------------------------------------------------------------- base map
BG = np.array([14, 14, 16]) / 255                    # near-black, as Day 26
base = BG + np.array([0.115, 0.12, 0.135]) * (shade ** 2.0)[..., None]
base[~land] = np.array([10, 11, 14]) / 255           # sea a touch darker than land

# Darken the top (title) and bottom (legend, credits) bands so text stays readable.
_rows = np.arange(H)[:, None]
SCRIM = np.clip(np.maximum((150 - _rows) / 110, (_rows - 1110) / 90), 0, 1) * 0.82

# ---------------------------------------------------------------- colour
# Velographs / Day 24 "polar" ramp: d3.interpolateRgbBasis(["#8700A7", "#25A39D", "#FDE725"])
_C0, _C1, _C2 = np.array([135, 0, 167]) / 255, np.array([37, 163, 157]) / 255, np.array([253, 231, 37]) / 255


def polar(t):
    """Uniform B-spline through the three ramp colours, t in [0, 1] -> RGB in [0, 1]."""
    t = np.clip(np.asarray(t, float), 0, 1)
    i = np.where(t >= 1, 1, np.floor(t * 2))[..., None]
    v0 = np.where(i < 0.5, 2 * _C0 - _C1, _C0)
    v1 = np.where(i < 0.5, _C0, _C1)
    v2 = np.where(i < 0.5, _C1, _C2)
    v3 = np.where(i < 0.5, _C2, 2 * _C2 - _C1)
    u = (t[..., None] - i / 2) * 2
    u2, u3 = u * u, u * u * u
    rgb = ((1 - 3 * u + 3 * u2 - u3) * v0 + (4 - 6 * u2 + 3 * u3) * v1
           + (1 + 3 * u + 3 * u2 - 3 * u3) * v2 + u3 * v3) / 6
    return np.clip(rgb, 0, 1)


RAMP_MIN, RAMP_MAX = 50.0, 150.0                     # km/h at the two ends of the ramp

# Opacity of the gust layer: the ERA5 storm shows faintly offshore and over the
# neighbours (France brighter); the downscaled footprint is shown over France only.
OPACITY_ERA5 = np.where(france, 1.0, 0.55) * in_era5_box
OPACITY_FRANCE = france.astype(float)


def paint(img, kmh, opacity):
    """Blend a gust field (km/h) onto an RGB float image. Calm air (< 35 km/h) stays clear."""
    kmh = np.nan_to_num(kmh, nan=0.0)
    alpha = np.clip((kmh - 35) / 35, 0, 1) * opacity * 0.9
    colour = polar((kmh - RAMP_MIN) / (RAMP_MAX - RAMP_MIN))
    return img * (1 - alpha[..., None]) + colour * alpha[..., None]


def to_image(img, scrim=True):
    """RGB float array -> PIL RGBA, with the text bands darkened."""
    if scrim:
        img = img * (1 - SCRIM[..., None]) + BG * SCRIM[..., None]
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype("uint8")).convert("RGBA")


# ---------------------------------------------------------------- lines
def _contours(level):
    """Iso-lines of the 1.5 km footprint over France, as pixel polylines (small islands dropped)."""
    field = ndimage.gaussian_filter(np.where(france, np.nan_to_num(footprint_1km5), 0), 1.0)
    return [[(p[1], p[0]) for p in c] for c in measure.find_contours(field, level) if len(c) > 25]


CONTOURS = {90: _contours(90), 120: _contours(120)}
CONTOUR_STYLE = {90: (236, 236, 241, 235), 120: (253, 231, 37, 255)}   # white, yellow


def draw_borders(im, scrim=True):
    """Country borders and coastlines, faded under the text bands."""
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for line in outlines["neighbours"]:
        d.line(line, fill=(120, 120, 135, 70), width=1)
    for line in outlines["france"]:
        d.line(line, fill=(190, 190, 205, 130), width=1)
    if scrim:
        a = np.asarray(layer.getchannel("A"), float) * (1 - SCRIM)
        layer.putalpha(Image.fromarray(a.astype("uint8")))
    im.alpha_composite(layer)


def draw_contours(im, progress=1.0):
    """Draw the 90 and 120 km/h lines, the first `progress` (0..1) of their length, with a glow."""
    for level, colour in CONTOUR_STYLE.items():
        segments = sorted(CONTOURS[level], key=len, reverse=True)
        budget = progress * sum(len(s) for s in segments)    # points left to draw
        layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for seg in segments:
            if budget <= 0:
                break
            n = int(min(len(seg), budget))
            budget -= n
            if n > 1:
                d.line(seg[:n], fill=colour, width=2, joint="curve")
        im.alpha_composite(layer.filter(ImageFilter.GaussianBlur(4)))
        im.alpha_composite(layer)


# ---------------------------------------------------------------- type
FONTS = os.path.join(DATA, "fonts")


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name + ".ttf"), size)


TEXT = (236, 236, 241)
TEXT_DIM = (154, 154, 166)
TEXT_FAINT = (108, 108, 118)


def shadow_text(im, xy, text, fnt, fill, anchor="la", blur=6):
    """Text with a soft dark halo, so it reads over any colour."""
    shadow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).text(xy, text, font=fnt, fill=(0, 0, 0, 230), anchor=anchor)
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(im).text(xy, text, font=fnt, fill=fill, anchor=anchor)
