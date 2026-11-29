"""Step 5 · Render the 4:5 video (1080 x 1350, 24 fps, about 27 s) and a still of the last frame.

The video in four acts:
  1. storm    ERA5 hourly max gusts, 10 Feb 07:00 -> 13 Feb 06:00 UTC, as visible
              28 km pixels; 4 interpolated frames per hour, with clock and timeline
  2. tomax    every pixel settles to its own worst hour, which IS the official C3S
              footprint (checked in step 4)
  3. sharpen  cross-fade to the C3S statistically downscaled footprint (1.5 km)
  4. lines    the 90 km/h (white) and 120 km/h (yellow) lines draw themselves

Frames are rendered in parallel (one process per core) into data/frames/,
then encoded with ffmpeg.

Run:  python 5_render_video.py            # full video
      python 5_render_video.py storm:42   # one test frame (hour 42 = 12 Feb 01:00)
      python 5_render_video.py final      # one test frame of the closing map
Writes: output/day-29-nils.mp4, output/day-29-nils-final.png
"""
import os
import shutil
import subprocess
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
from pyproj import Transformer

import style
from grid import WIDTH as W, HEIGHT as H, PIXEL as S, X0, Y1
from style import TEXT, TEXT_DIM, TEXT_FAINT, font, shadow_text

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT = os.path.join(HERE, "output")
FRAMES = os.path.join(HERE, "data", "frames")
FPS = 24

# ---------------------------------------------------------------- numbers shown on screen
KM2_PER_PIXEL = S * S / 1e6
times = pd.to_datetime(style.grid["times"])                         # hour ENDING at each timestamp
hourly_max = np.array([np.nanmax(np.where(style.france, g, np.nan)) for g in style.gust])
_fr = style.france & np.isfinite(style.footprint_1km5)
AREA_90 = (_fr & (style.footprint_1km5 >= 90)).sum() * KM2_PER_PIXEL
SHARE_90 = (_fr & (style.footprint_1km5 >= 90)).sum() / _fr.sum()
PEAK_KMH = np.nanmax(np.where(_fr, style.footprint_1km5, np.nan))
PEAK_ROW, PEAK_COL = np.unravel_index(np.nanargmax(np.where(_fr, style.footprint_1km5, np.nan)), (H, W))

# ---------------------------------------------------------------- places
_to_l93 = Transformer.from_crs(4326, 2154, always_xy=True)


def lonlat_to_px(lon, lat):
    x, y = _to_l93.transform(lon, lat)
    return (x - X0) / S, (Y1 - y) / S


TOWNS = [(name, *lonlat_to_px(lon, lat)) for name, lon, lat in [
    ("Paris", 2.35, 48.86), ("Bordeaux", -0.58, 44.84), ("Toulouse", 1.44, 43.60), ("Nantes", -1.55, 47.22),
    ("Lyon", 4.84, 45.76), ("Marseille", 5.37, 43.30), ("Perpignan", 2.90, 42.70)]]

# ---------------------------------------------------------------- type and layout
F_KICKER = font("IBMPlexMono-Medium", 15)
F_TITLE = font("IBMPlexSans-SemiBold", 40)
F_DEK = font("IBMPlexSans-Regular", 19)
F_CLOCK = font("IBMPlexMono-Medium", 56)
F_CLOCK_SUB = font("IBMPlexMono-Regular", 22)
F_TICK = font("IBMPlexMono-Regular", 13)
F_NUMBER = font("IBMPlexSans-SemiBold", 30)
F_LABEL = font("IBMPlexSans-Regular", 16)
F_TOWN = font("IBMPlexSans-Medium", 15)
F_CREDIT = font("IBMPlexSans-Regular", 12)
F_STAGE = font("IBMPlexSans-SemiBold", 34)
F_PEAK = font("IBMPlexSans-SemiBold", 15)

LEGEND_X0, LEGEND_X1, LEGEND_Y = 40, 420, 1268
TIMELINE_X0, TIMELINE_X1, TIMELINE_Y = 560, W - 40, 1268

STAGE_TEXT = {
    "tomax": ("Every pixel's worst hour", "= the official C3S footprint for Nils (ERA5, 28 km)"),
    "sharpen": ("Sharpened to 1.5 km", "Copernicus statistical downscaling, for terrain and wind-shear effects"),
    "lines": ("Where it was strong enough to hurt", "90 km/h (white) and 120 km/h (yellow), worst gust over 72 h"),
}
STAGE_TEXT["final"] = STAGE_TEXT["lines"]


def legend(d, title):
    """Colour ramp with km/h ticks, bottom left."""
    ramp = (style.polar(np.linspace(0, 1, LEGEND_X1 - LEGEND_X0)) * 255).astype("uint8")
    for i, colour in enumerate(ramp):
        d.line([LEGEND_X0 + i, LEGEND_Y, LEGEND_X0 + i, LEGEND_Y + 6], fill=tuple(colour))
    for v in (50, 75, 100, 125, 150):
        x = LEGEND_X0 + (v - style.RAMP_MIN) / (style.RAMP_MAX - style.RAMP_MIN) * (LEGEND_X1 - LEGEND_X0)
        d.text((x, LEGEND_Y + 14), f"{v}", font=F_TICK, fill=(139, 139, 149), anchor="ma")
    d.text((LEGEND_X0, LEGEND_Y - 22), title, font=F_TICK, fill=(139, 139, 149))


def timeline(d, hour):
    """72-hour bar, bottom right, with day ticks and a marker at `hour` (0..71)."""
    d.line([TIMELINE_X0, TIMELINE_Y + 3, TIMELINE_X1, TIMELINE_Y + 3], fill=(70, 70, 80), width=2)
    start, end = times[0] - pd.Timedelta("1h"), times[-1]
    for day in (11, 12, 13):
        x = TIMELINE_X0 + (pd.Timestamp(f"2026-02-{day}") - start) / (end - start) * (TIMELINE_X1 - TIMELINE_X0)
        d.line([x, TIMELINE_Y - 2, x, TIMELINE_Y + 8], fill=(110, 110, 120))
        d.text((x, TIMELINE_Y + 14), f"{day} Feb", font=F_TICK, fill=(139, 139, 149), anchor="ma")
    x = TIMELINE_X0 + (hour + 1) / 72 * (TIMELINE_X1 - TIMELINE_X0)
    d.rectangle([x - 1, TIMELINE_Y - 5, x + 1, TIMELINE_Y + 11], fill="white")


def frame(stage, value=1.0):
    """One video frame.

    stage 'storm':   value = fractional hour index, 0..71 (interpolated between hours)
    stage 'tomax', 'sharpen', 'lines':  value = transition progress, 0..1
    stage 'final':   the closing map
    """
    img = style.base.copy()
    if stage == "storm":
        i = int(np.floor(value))
        j, a = min(i + 1, 71), value - i
        img = style.paint(img, style.gust[i] * (1 - a) + style.gust[j] * a, style.OPACITY_ERA5)
    elif stage == "tomax":
        img = style.paint(img, style.gust[71] * (1 - value) + style.footprint_28km * value, style.OPACITY_ERA5)
    elif stage == "sharpen":
        img = style.paint(img, style.footprint_28km, style.OPACITY_ERA5 * (1 - value))
        img = style.paint(img, style.footprint_1km5, style.OPACITY_FRANCE * value)
    else:
        img = style.paint(img, style.footprint_1km5, style.OPACITY_FRANCE)

    im = style.to_image(img)
    style.draw_borders(im)
    if stage in ("lines", "final"):
        style.draw_contours(im, value if stage == "lines" else 1.0)

    d = ImageDraw.Draw(im)
    for name, x, y in TOWNS:
        d.ellipse([x - 2.5, y - 2.5, x + 2.5, y + 2.5], fill=TEXT)
        shadow_text(im, (x + 7, y - 9), name, F_TOWN, TEXT, blur=3)

    # title block
    shadow_text(im, (40, 34), "DAY 29 · RASTER", F_KICKER, TEXT_DIM)
    shadow_text(im, (40, 56), "Storm Nils, pixel by pixel", F_TITLE, TEXT)
    shadow_text(im, (41, 108), "Wind gusts over France, 10–13 February 2026, from ERA5 reanalysis", F_DEK, (180, 180, 191))

    d = ImageDraw.Draw(im)
    if stage == "storm":
        clock = times[0] + pd.Timedelta(hours=value)
        shadow_text(im, (38, 1150), f"{clock.day} Feb {clock:%H}:00", F_CLOCK, TEXT)
        shadow_text(im, (40, 1214), "UTC · strongest gust each hour", F_CLOCK_SUB, TEXT_DIM)
        now = np.interp(value, np.arange(72), hourly_max)
        shadow_text(im, (W - 40, 1150), f"{now:.0f} km/h", F_NUMBER, TEXT, anchor="ra")
        shadow_text(im, (W - 40, 1188), "strongest gust in France right now", F_LABEL, TEXT_DIM, anchor="ra")
        legend(d, "GUST, KM/H · 28 KM PIXELS")
        timeline(d, value)
    else:
        heading, sub = STAGE_TEXT[stage]
        shadow_text(im, (38, 1150), heading, F_STAGE, TEXT)
        shadow_text(im, (40, 1196), sub, F_LABEL, (180, 180, 191))
        legend(d, "WORST GUST, KM/H · " + ("28 KM" if stage == "tomax" else "1.5 KM"))
        if stage in ("lines", "final"):
            # the closing numbers fade in with the lines
            alpha = int(255 * (value if stage == "lines" else 1))
            layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ld = ImageDraw.Draw(layer)
            area = f"{round(AREA_90, -3):,.0f}".replace(",", " ")
            ld.text((W - 40, 1236), f"{area} km²", font=F_NUMBER, fill=TEXT + (alpha,), anchor="ra")
            ld.text((W - 40, 1272), f"of France above 90 km/h ({SHARE_90:.0%})", font=F_LABEL, fill=TEXT_DIM + (alpha,), anchor="ra")
            ld.ellipse([PEAK_COL - 4, PEAK_ROW - 4, PEAK_COL + 4, PEAK_ROW + 4], outline=(253, 231, 37, alpha), width=2)
            ld.text((PEAK_COL - 12, PEAK_ROW), f"{PEAK_KMH:.0f} km/h", font=F_PEAK, fill=(253, 231, 37, alpha), anchor="rm")
            im.alpha_composite(layer)

    d = ImageDraw.Draw(im)
    d.text((W - 40, 1306), "Max 10 m gust per hour; footprint = max over 72 h centred on 11 Feb 18:00 UTC (Hodges track 1903)",
           font=F_CREDIT, fill=TEXT_FAINT, anchor="ra")
    d.text((W - 40, 1324), "ERA5 (ARCO Zarr) · C3S windstorm footprints, Copernicus/ECMWF · RGE ALTI © IGN · Natural Earth",
           font=F_CREDIT, fill=TEXT_FAINT, anchor="ra")
    return im.convert("RGB")


# ---------------------------------------------------------------- timeline of the video
def ease(x):
    """Cosine ease-in-out on 0..1."""
    return 0.5 - 0.5 * np.cos(np.pi * np.clip(x, 0, 1))


PLAN = (
    [("storm", 0.0)] * 18                                                    # 0.75 s hold
    + [("storm", t) for t in np.arange(0, 71.001, 0.25)]                     # 72 h in 12 s
    + [("storm", 71.0)] * 12
    + [("tomax", ease(x)) for x in np.linspace(0, 1, 30)] + [("tomax", 1.0)] * 48
    + [("sharpen", ease(x)) for x in np.linspace(0, 1, 42)] + [("sharpen", 1.0)] * 36
    + [("lines", ease(x)) for x in np.linspace(0, 1, 54)] + [("final", 1.0)] * 120   # 5 s hold
)
UNIQUE = list(dict.fromkeys(PLAN))          # holds repeat a frame: render each one once


def render_unique(index):
    """Worker: render one distinct frame to disk (module-level so it pickles on macOS)."""
    stage, value = UNIQUE[index]
    frame(stage, value).save(os.path.join(FRAMES, f"u_{index:04d}.png"))


if __name__ == "__main__":
    os.makedirs(OUTPUT, exist_ok=True)

    if len(sys.argv) > 1:                   # test frames only
        for arg in sys.argv[1:]:
            stage, _, value = arg.partition(":")
            frame(stage, float(value or 1)).save(os.path.join(OUTPUT, f"test_{stage}_{value or 1}.png"))
        sys.exit()

    shutil.rmtree(FRAMES, ignore_errors=True)
    os.makedirs(FRAMES)
    with Pool(os.cpu_count()) as pool:
        pool.map(render_unique, range(len(UNIQUE)))
    # number the frames in playback order (hard links, no copies)
    for n, key in enumerate(PLAN):
        os.link(os.path.join(FRAMES, f"u_{UNIQUE.index(key):04d}.png"), os.path.join(FRAMES, f"{n:04d}.png"))

    video = os.path.join(OUTPUT, "day-29-nils.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", os.path.join(FRAMES, "%04d.png"),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", video], check=True)
    frame("final").save(os.path.join(OUTPUT, "day-29-nils-final.png"))
    print(f"{len(PLAN)} frames ({len(UNIQUE)} distinct), {len(PLAN) / FPS:.1f} s -> {video}")
