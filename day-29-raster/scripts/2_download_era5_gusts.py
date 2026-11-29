"""Step 2 · Read hourly ERA5 wind gusts for Storm Nils from Google's public ARCO-ERA5 Zarr store.

ARCO-ERA5 is ERA5 re-packaged as one analysis-ready, cloud-optimised Zarr store,
so a time and space slice is a direct read: no queue and no API key. (The CDS
queue for CERRA, the 5.5 km European reanalysis, was over 2,000 requests deep.)

Variable: "10m_wind_gust_since_previous_post_processing", the maximum 10 m gust
in the hour ending at each timestamp. This is the same field the C3S footprint is
built from, so the per-pixel maximum over the footprint's 72-hour window equals
the official 28 km footprint exactly (checked in step 4).

We keep a box around France (41-52 N, 6 W - 10 E) for 10-13 Feb 2026; step 4
trims it to the footprint window, 10 Feb 07:00 -> 13 Feb 06:00 UTC.

Run:  python 2_download_era5_gusts.py
Writes: data/era5/nils_era5_gust.nc   (96 hours x 45 x 65 cells, about 1 MB)
"""
import os

import xarray as xr

STORE = "gs://gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3"
VARIABLE = "10m_wind_gust_since_previous_post_processing"

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "era5")
os.makedirs(OUT, exist_ok=True)

# Lazy open: only metadata is read here; gcsfs fetches chunks on demand.
ds = xr.open_zarr(STORE, chunks=None, storage_options={"token": "anon"})
gust = ds[VARIABLE]

# ERA5 longitudes run 0..360 and latitudes run north to south, so France
# straddles the 0 deg meridian: take the western part (354..360) and the eastern
# part (0..10) separately and join them with longitudes shifted to -6..10.
time = slice("2026-02-10T00", "2026-02-13T23")
west = gust.sel(time=time, latitude=slice(52, 41), longitude=slice(354, 360))
east = gust.sel(time=time, latitude=slice(52, 41), longitude=slice(0, 10))
france_box = xr.concat([west.assign_coords(longitude=west.longitude - 360), east], dim="longitude")

if france_box.sizes["time"] == 0:
    raise SystemExit("The store does not reach February 2026 yet.")

france_box = france_box.load()          # the actual download, a few MB
target = os.path.join(OUT, "nils_era5_gust.nc")
france_box.to_dataset(name="gust").to_netcdf(target)
print("saved", target, dict(france_box.sizes),
      "max", round(float(france_box.max()) * 3.6), "km/h")
