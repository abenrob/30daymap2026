# Day 29 · Raster: Storm Nils, pixel by pixel

Storm Nils crossed south-west France on 11 and 12 February 2026. This day shows its wind gusts hour by hour as raw ERA5 pixels (28 km), lets every pixel settle to its worst hour, which is exactly the official Copernicus (C3S) windstorm footprint for Nils, then sharpens to the C3S statistically downscaled footprint at 1.5 km and draws the 90 and 120 km/h lines on it.

Video: `images/day-29-nils.mp4` (1080 x 1350, 4:5, 27 s). Live page: `index.html`.

## Numbers

| | |
| --- | --- |
| Storm | Nils = C3S Hodges track 1903: track 10 Feb 18:00 to 13 Feb 18:00 UTC, footprint centred on 11 Feb 18:00 UTC |
| Footprint window | 72 hourly ERA5 values, 10 Feb 07:00 to 13 Feb 06:00 UTC (each value is the max gust in the hour ending at its timestamp) |
| Max over the window vs official 28 km footprint | identical over France (largest difference 0.001 km/h) |
| Worst hour over France | 12 Feb 01:00 UTC, 140 km/h |
| Peak gust, 28 km footprint | 140 km/h |
| Peak gust, 1.5 km footprint | 154 km/h, Landes coast (1.29 W, 44.01 N) |
| France above 90 km/h | 147,119 km², 27 % (1.5 km); 172,002 km², 31 % (28 km) |
| France above 120 km/h | 12,667 km² (1.5 km); 18,686 km² (28 km) |

Areas are counted on the 1.08 km Lambert-93 render grid over mainland France and Corsica.

## Method

Run in order from this folder, in the conda environment `environment.yml`:

1. `1_download_storm_footprints.py`: C3S windstorm footprints for Nils from the Climate Data Store (`cdsapi`, needs a CDS account and the dataset licence), full European domain, original 0.25° and downscaled 0.016°.
2. `2_download_era5_gusts.py`: hourly ERA5 `10m_wind_gust_since_previous_post_processing` for a box around France, 10 to 13 Feb, read lazily from Google's public ARCO-ERA5 Zarr store with xarray and gcsfs.
3. `3_download_basemap.py`: IGN RGE ALTI elevation on the render grid from the Géoplateforme WMS-R, Natural Earth borders, IBM Plex fonts.
4. `4_build_render_grid.py`: everything onto one Lambert-93 grid (`grid.py`, 1080 x 1350 px at 1.08 km). Nearest-neighbour resampling keeps the 28 km cells as visible blocks. Checks the 72-hour max against the official footprint and prints the numbers above.
5. `5_render_video.py`: frames with PIL in the Day 24/26 layout (`style.py`: dark hillshade, Velographs "polar" ramp, IBM Plex), rendered in parallel, encoded with ffmpeg. Gusts are interpolated linearly between hours for smooth playback (4 frames per hour).
6. `6_make_preview.py`: the 1600 x 900 gallery preview, the same corner of France at 28 km and at 1.5 km.

## Limits

- ERA5 and its footprint are a reanalysis, not observations: a 28 km cell holds one value. Coastal and mountain gusts are smoothed.
- The 1.5 km footprint is C3S statistical downscaling of that maximum, adjusting for terrain and wind-shear effects. The detail is modelled, not measured, and it covers land only.
- The 90 and 120 km/h lines are drawn on the downscaled footprint. 25 m/s (90 km/h) is the highest of the catalogue's own summary thresholds; it is a reading aid, not a damage model.
- The motion between hours in the video is interpolated; the hourly values are ERA5's.

## What broke

- Footprints are filed by the date the storm track starts. Asking for 13 Feb returned track 1904, the low that followed Nils; Nils is under 10 Feb. TempestExtremes does not list Nils at all, so Hodges it is.
- The catalogue's "decontaminated" storm area is a corridor about 1,500 to 2,000 km wide along the whole track, covering 99 % of France, so it is no use as an outline here. Hence the iso-gust lines.
- Taking the max over the whole 10-13 Feb download overshoots the footprint by up to 9 m/s in places: that is track 1904 arriving. The animation stops at 13 Feb 06:00.
- CERRA (5.5 km European reanalysis) was the first choice for the moving storm. The request waited behind 2,445 others for 100 slots, so ERA5 from ARCO it is, which also keeps the animation and the footprint on the same source.

## Data and licences

ERA5 hourly reanalysis, Copernicus Climate Change Service (C3S) / ECMWF, via Google's ARCO-ERA5 Zarr store. C3S, Windstorm tracks and footprints derived from reanalysis over Europe between 1940 to present (doi:10.24381/bf1f06a9). Both under the Copernicus licence. Elevation: IGN RGE ALTI via the Géoplateforme, Licence Ouverte 2.0. Borders: Natural Earth, public domain. Type: IBM Plex, SIL Open Font License.
