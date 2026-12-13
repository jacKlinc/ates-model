# ates-model

A learned Avalanche Terrain Exposure Scale (ATES) classifier for Sea to Sky
and the Banff/Yoho/Kootenay Rockies, to be shown as a map layer in
[ski-conditions](https://github.com/jacKlinc/ski-conditions).

Scope:
- **Output:** ATES classes 1 to 3 at 30 m, precomputed as tiles. Model
  output, not official ATES.
- **Bar:** it ships only if its macro F1 beats AutoATES v2 on held-out
  terrain in both regions, with recall for class 2 (challenging) the key
  number.
- **Labels:** Avalanche Canada's published ATES zones. They are not in this
  repo and must never be committed.

## Running it

Needs [uv](https://docs.astral.sh/uv/) and GDAL's `gdalwarp` on the path.

```bash
uv sync
# Build the training table (fetches Copernicus DEM tiles; a few minutes).
ATES_DATA=~/repos/ski-conditions/data/ates uv run python -m ates_model build
# Score the models.
uv run python -m ates_model evaluate
uv run pytest
```

`ATES_DATA` is a folder with ski-conditions' `index.json` and the KMZs it
lists. Everything built goes in `data/` and `out/`, both git-ignored.

## How it's tested

A model is scored only on terrain it didn't train on. Three tests:

- **kNNDM blocks** (the main score). Every area is cut into drainage
  basins of about 2 km². The basins are grouped into 5 folds by k-fold
  nearest-neighbour distance matching ([Linnenbrink et al.
  2024](https://gmd.copernicus.org/articles/17/5897/2024/)). It picks the
  grouping whose test pixels are as far from the training pixels as the
  map's pixels are from labelled terrain, so the test is as hard as the
  real job. Training pixels within 1 km of a test pixel are dropped, so
  neighbourhood features and zones drawn across a basin line don't leak.
  The buffer must stay at least as wide as the widest feature window.
- **Whole areas**: each ATES area lands entirely in one fold, for
  comparison.
- **Cross-region**: train without a region, test on it.

Scores are macro F1 over classes 1–3, plus recall per class, for all
pixels and per region.

**Rockies labels.** Avalanche Canada has no ATES areas in Banff, Yoho or
Kootenay: Parks Canada maps the parks, and publishes them only as images.
Until there are Rockies labels, the six areas on the east side of the
Columbia Mountains around Golden (`east-columbias`) are the stand-in test.

Elevation: Copernicus GLO-30 DEM (c) DLR e.V. 2010-2014 and (c) Airbus
Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European
Union and ESA.
