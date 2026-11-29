"""Step 3 · Download the basemap ingredients: relief, borders and fonts.

  - Relief: IGN RGE ALTI elevation from the Géoplateforme WMS-R (Licence Ouverte 2.0),
    requested directly on the render grid in Lambert-93, at twice the video
    resolution (540 m) so the hillshade can be smoothed down. Covers France only.
  - Borders and coastlines: Natural Earth 1:10m admin-0 countries (public domain).
  - Type: IBM Plex Sans and Mono (SIL Open Font License), as in Days 24 and 26.

The render grid is defined once in grid.py and shared by every step.

Run:  python 3_download_basemap.py
Writes: data/basemap/dem_l93_540m.bil, data/basemap/ne_10m_admin_0_countries.geojson,
        data/fonts/*.ttf
"""
import os

import requests

from grid import X0, Y0, X1, Y1, WIDTH, HEIGHT

HERE = os.path.dirname(os.path.abspath(__file__))
BASEMAP = os.path.join(HERE, "data", "basemap")
FONTS = os.path.join(HERE, "data", "fonts")
os.makedirs(BASEMAP, exist_ok=True)
os.makedirs(FONTS, exist_ok=True)


def fetch(url, target, params=None):
    """Download url to target once; skip if the file is already there."""
    if os.path.exists(target):
        print("have", os.path.basename(target))
        return
    r = requests.get(url, params=params, timeout=300)
    r.raise_for_status()
    with open(target, "wb") as f:
        f.write(r.content)
    print("saved", os.path.basename(target), len(r.content) // 1000, "kB")


# Elevation as raw 32-bit floats (BIL), 2x the video grid. Nodata outside France is -99999.
fetch(
    "https://data.geopf.fr/wms-r",
    os.path.join(BASEMAP, "dem_l93_540m.bil"),
    params={
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap",
        "LAYERS": "ELEVATION.ELEVATIONGRIDCOVERAGE", "STYLES": "",
        "CRS": "EPSG:2154", "BBOX": f"{X0},{Y0},{X1},{Y1}",
        "WIDTH": 2 * WIDTH, "HEIGHT": 2 * HEIGHT,
        "FORMAT": "image/x-bil;bits=32",
    },
)

fetch(
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_0_countries.geojson",
    os.path.join(BASEMAP, "ne_10m_admin_0_countries.geojson"),
)

PLEX = "https://raw.githubusercontent.com/IBM/plex/master/packages"
for family, name in [("plex-sans", "IBMPlexSans-Regular"), ("plex-sans", "IBMPlexSans-Medium"),
                     ("plex-sans", "IBMPlexSans-SemiBold"), ("plex-mono", "IBMPlexMono-Regular"),
                     ("plex-mono", "IBMPlexMono-Medium")]:
    fetch(f"{PLEX}/{family}/fonts/complete/ttf/{name}.ttf", os.path.join(FONTS, f"{name}.ttf"))
