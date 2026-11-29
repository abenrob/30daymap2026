"""Step 1 · Download the Copernicus (C3S) windstorm footprints for Storm Nils.

The C3S catalogue "Windstorm tracks and footprints derived from reanalysis over
Europe between 1940 to present" stores one footprint per storm track: the
maximum 10 m wind gust over a 72-hour window centred on the storm's peak.

Footprints are filed under the date the storm TRACK STARTS, not the date it hit.
Nils is Hodges track 1903, which starts on 10 Feb 2026 at 18:00 UTC (peak over
France on the night of 11-12 Feb). Asking for 13 Feb instead returns track 1904,
the low that followed Nils, so the date below matters.

We download the full European domain at both resolutions:
  - original:   0.25 deg ERA5 grid (about 28 x 19 km over France)
  - downscaled: 0.016 deg (about 1.8 x 1.2 km), statistically downscaled by C3S

Needs a CDS account, ~/.cdsapirc with your API token, and the dataset licence
accepted on its CDS page (Download tab).

Run:  python 1_download_storm_footprints.py
Writes: data/footprints/storm_footprint-hodges-raw-20260210-1903-{original,downscaled}-full-v1_0.nc
"""
import os
import zipfile

import cdsapi

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "footprints")
os.makedirs(OUT, exist_ok=True)

client = cdsapi.Client()

for resolution in ["original", "downscaled"]:
    archive = os.path.join(OUT, f"nils_{resolution}.zip")
    if not os.path.exists(archive):
        client.retrieve(
            "sis-european-wind-storm-reanalysis",
            {
                "product": "windstorm_footprint",
                "variable": "all",
                "tracking_algorithm": ["hodges"],          # TempestExtremes does not list Nils
                "event_aggregation": "single_event",
                "windstorm_footprint_resolution": resolution,
                "spatial_extent": "full_domain",           # whole Europe, not clipped to the storm area
                "year": ["2026"],
                "month": ["02"],
                "day": ["10"],                             # track start date of Nils
            },
            archive,
        )
    # each archive holds a single NetCDF file
    with zipfile.ZipFile(archive) as z:
        z.extractall(OUT)
        print(resolution, "->", z.namelist())
