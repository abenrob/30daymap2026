"""Step 4 · Put every layer onto the shared render grid (grid.py) and check the numbers.

Inputs (steps 1-3): ERA5 hourly gusts, the two C3S footprints, IGN elevation,
Natural Earth borders.
Outputs:
  data/render_grid.npz   gust frames, footprints, relief and masks, all 1350 x 1080
  data/outlines.pkl      France and neighbour borders as pixel polylines

Every raster is resampled by NEAREST neighbour on purpose: the 28 km ERA5 cells
stay visible as blocks in the video, which is the point of the piece.

Run:  python 4_build_render_grid.py
"""
import json
import os
import pickle

import numpy as np
import xarray as xr
from matplotlib.colors import LightSource
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy import ndimage
from shapely import transform as shp_transform
from shapely.geometry import box, shape

from grid import WIDTH as W, HEIGHT as H, PIXEL as S, X0, Y1

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
KM2_PER_PIXEL = S * S / 1e6

# ---------------------------------------------------------------- pixel centres
xs = X0 + (np.arange(W) + 0.5) * S
ys = Y1 - (np.arange(H) + 0.5) * S
XX, YY = np.meshgrid(xs, ys)
LON, LAT = Transformer.from_crs(2154, 4326, always_xy=True).transform(XX, YY)


def nearest_index(axis, values):
    """Index of the nearest cell on a regular, ascending 1-D axis."""
    a = np.asarray(axis)
    step = a[1] - a[0]
    return np.clip(np.rint((values - a[0]) / step).astype(int), 0, len(a) - 1)


# ---------------------------------------------------------------- ERA5 hourly gusts
# The footprint is the max over 72 h centred on 11 Feb 18:00 UTC. Each value is the
# max gust in the hour ENDING at its timestamp, so the 72 values run 07:00 -> 06:00.
gust = xr.open_dataset(os.path.join(DATA, "era5", "nils_era5_gust.nc")).gust
gust = gust.sel(time=slice("2026-02-10T07", "2026-02-13T06")).sortby("latitude")
assert gust.sizes["time"] == 72, gust.sizes
iy = nearest_index(gust.latitude.values, LAT)
ix = nearest_index(gust.longitude.values, LON)
gust_kmh = gust.values[:, iy, ix].astype(np.float32) * 3.6          # (72, H, W)
times = gust.time.values.astype("datetime64[m]").astype(str)
# pixels outside the downloaded box would repeat its edge cells: mask them in the render
in_era5_box = (LON >= -6.1) & (LON <= 10.1) & (LAT >= 40.9) & (LAT <= 52.1)


# ---------------------------------------------------------------- C3S footprints
def load_footprint(resolution):
    path = os.path.join(DATA, "footprints", f"storm_footprint-hodges-raw-20260210-1903-{resolution}-full-v1_0.nc")
    da = xr.open_dataset(path)["footprint"].squeeze().sortby("latitude")
    rows = nearest_index(da.latitude.values, LAT)
    cols = nearest_index(da.longitude.values, LON)
    return (da.values[rows, cols] * 3.6).astype(np.float32)        # km/h; sea is NaN in "downscaled"


footprint_28km = load_footprint("original")
footprint_1km5 = load_footprint("downscaled")


# ---------------------------------------------------------------- France and neighbours
countries = json.load(open(os.path.join(DATA, "basemap", "ne_10m_admin_0_countries.geojson")))
to_lambert93 = Transformer.from_crs(4326, 2154, always_xy=True)
window = box(-12, 35, 16, 56)


def to_pixels(geom):
    """Lon/lat geometry -> Lambert-93 -> pixel coordinates (x right, y down)."""
    geom = shp_transform(geom.intersection(window), lambda c: np.column_stack(to_lambert93.transform(c[:, 0], c[:, 1])))
    return shp_transform(geom, lambda c: np.column_stack(((c[:, 0] - X0) / S, (Y1 - c[:, 1]) / S)))


def polygons(geom):
    return [p for p in getattr(geom, "geoms", [geom]) if not p.is_empty]


def rasterize(geoms):
    """Boolean mask of the pixels inside any of the geometries."""
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    for g in geoms:
        for p in polygons(to_pixels(g)):
            d.polygon(list(p.exterior.coords), fill=1)
            for hole in p.interiors:
                d.polygon(list(hole.coords), fill=0)
    return np.asarray(im) > 0


def outlines(geom):
    return [list(r.coords) for p in polygons(to_pixels(geom)) for r in [p.exterior, *p.interiors]]


france_geom, neighbours = None, []
for feature in countries["features"]:
    g = shape(feature["geometry"])
    if not g.intersects(window):
        continue
    if feature["properties"]["ADM0_A3"] == "FRA":
        france_geom = g.intersection(box(-6, 41, 10, 52))       # mainland and Corsica, no overseas
    else:
        neighbours.append(g)
france = rasterize([france_geom])
land = france | rasterize(neighbours)


# ---------------------------------------------------------------- relief
# Multi-directional hillshade at 540 m, averaged down to the 1.08 km grid.
dem = np.fromfile(os.path.join(DATA, "basemap", "dem_l93_540m.bil"), dtype="<f4").reshape(2 * H, 2 * W)
dem = np.where(dem < -1000, 0, dem)                             # nodata outside France
dem = ndimage.gaussian_filter(dem, 1.2)
shade = np.mean([LightSource(az, 40).hillshade(dem, vert_exag=4, dx=540, dy=540) for az in (315, 270, 0)], axis=0)
shade = shade.reshape(H, 2, W, 2).mean(axis=(1, 3))
shade = (shade - shade.min()) / (shade.max() - shade.min())
shade = np.where(france, shade, 0.55)                           # flat grey outside France


# ---------------------------------------------------------------- save
np.savez_compressed(os.path.join(DATA, "render_grid.npz"),
                    gust=gust_kmh, times=times, footprint_28km=footprint_28km, footprint_1km5=footprint_1km5,
                    france=france, land=land, shade=shade, in_era5_box=in_era5_box)
pickle.dump({"france": outlines(france_geom), "neighbours": [l for g in neighbours for l in outlines(g)]},
            open(os.path.join(DATA, "outlines.pkl"), "wb"))


# ---------------------------------------------------------------- checks and numbers for the post
diff = np.abs(gust_kmh.max(axis=0) - footprint_28km)[france].max()
print(f"max over 72 h vs official 28 km footprint, largest difference over France: {diff:.3f} km/h")
for name, a in [("28 km footprint", footprint_28km), ("1.5 km footprint", footprint_1km5)]:
    m = france & np.isfinite(a)
    print(f"{name}: France max {np.nanmax(np.where(m, a, np.nan)):.0f} km/h, "
          f">= 90 km/h {(m & (a >= 90)).sum() * KM2_PER_PIXEL:,.0f} km2 "
          f"({(m & (a >= 90)).sum() / m.sum():.0%} of France), "
          f">= 120 km/h {(m & (a >= 120)).sum() * KM2_PER_PIXEL:,.0f} km2")
r, c = np.unravel_index(np.nanargmax(np.where(france, footprint_1km5, np.nan)), footprint_1km5.shape)
print(f"peak gust at {LON[r, c]:.2f} E, {LAT[r, c]:.2f} N")
hourly = [np.nanmax(np.where(france, g, np.nan)) for g in gust_kmh]
print(f"peak hour over France: {times[int(np.argmax(hourly))]} UTC, {max(hourly):.0f} km/h")
