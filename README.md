# ates-model

A learned **Avalanche Terrain Exposure Scale (ATES)** classifier: simple,
challenging or complex for every 30 m pixel, for the Sea to Sky and the
Banff/Yoho/Kootenay Rockies. It's shown as a map layer in
[ski-conditions](https://github.com/jacKlinc/ski-conditions).

Its output is a model's estimate. It is not an official ATES map and is not
a substitute for one.

## Scores

Macro F1 over classes 1–3. Every score is on terrain the model did not
train on.

### Spatial cross-validation: 175 Avalanche Canada ATES areas, 3.6 M pixels

| Model | Macro F1 |
|---|---|
| **Two-stage LightGBM** (terrain, land cover, then nearby predictions), tuned | **0.800** |
| One-stage LightGBM, tuned | 0.796 |
| Slope-only lookup (baseline) | 0.646 |

By region (two-stage, tuned): Sea to Sky **0.773**, east Columbias 0.738,
rest of BC 0.798.

Against **AutoATES v2** on the areas where both were scored (a small sample:
AutoATES v2 in Python takes hours per area):

| | This model | AutoATES v2 |
|---|---|---|
| With AutoATES's forest step (3 areas) | **0.753** | 0.484 |
| Without it (1 area) | **0.749** | 0.610 |

### Expert maps: Bow Summit and Connaught Creek

Three experts each mapped these two areas independently, pixel by pixel
([Sykes et al. 2024](https://nhess.copernicus.org/articles/24/947/2024/),
data on [OSF](https://doi.org/10.17605/OSF.IO/ZXJW5)). They are a test set
only: no training label lies within 13 km of either. Bow Summit is the only
expert-mapped test in the Rockies.

| | Bow Summit | Connaught Creek |
|---|---|---|
| **This model vs each expert** | **0.741** | 0.580 |
| Experts vs each other | 0.739 | 0.637 |
| AutoATES v2 vs each expert (tuned on these two areas by the paper) | 0.751 | 0.644 |

At Bow Summit the model agrees with each expert as closely as the experts
agree with each other. At Connaught it rates higher than the experts: they
call a lot of forested, ~28° runout terrain simple, where Avalanche
Canada's public maps, which the model learned from, usually say
challenging. It never rates their complex terrain simple, at either area.

### What limits the score

Two experts mapping the same ground agree at 0.64–0.74, so about 0.8 is
close to what hand-drawn labels can show. Most of the model's remaining
error sits on zone edges:

| Distance from a hand-drawn zone edge | Share of pixels | Macro F1 |
|---|---|---|
| 0–60 m | 17% | 0.58 |
| 60–150 m | 20% | 0.77 |
| more than 150 m | 63% | 0.84 |

### Leaning towards the higher rating

Rating complex terrain lower is the dangerous error. Two rules applied
after the model trade false alarms for fewer of those errors, with no
retraining:

- **Weighted up:** scale the challenging and complex probabilities by
  1.6 and 1.8 before picking a class, so close calls go up.
- **Complex buffer:** rate everything within 60 m of predicted complex
  terrain complex too.

On held-out Avalanche Canada terrain:

| Setting | Complex rated lower | Complex rated simple | Challenging rated simple | Simple rated higher | Macro F1 |
|---|---|---|---|---|---|
| Tuned for F1 | 22% | 0.6% | 15% | 12% | 0.800 |
| Weighted up + 60 m complex buffer | **9%** | **0.3%** | **9%** | 18% | 0.753 |

## How it works

1. **Labels.** Avalanche Canada's published ATES zones, burnt onto a 30 m
   grid. They are not in this repo and must never be committed.
2. **Features** (about 60 per pixel):
   - Terrain from NRCan's MRDEM: slope at several scales, curvature,
     position, relief, slope spread.
   - Release areas and what lies below them: alpha angle and path length
     along the flow line.
   - Forest: canopy height and cover (surface minus ground model) and ESA
     WorldCover land cover.
3. **Model.** LightGBM. A second LightGBM then sees the first one's
   predictions averaged over 300 m, 660 m and 1.3 km around each pixel,
   which learns that a gentle bench inside complex terrain is complex.

### Flow-Py and PRA ports

`ates_model.runout_map` runs both over whole regions, with AutoATES v2.0's
settings, for ski-conditions' runout layer: release areas, and the ground
Flow-Py paths reach below them. About a minute per 15 km chunk. Like
AutoATES, it applies no forest friction, so runout runs through trees.

AutoATES v2's slow parts, ported so they can run over whole regions. Both
give the original's output, quirks included. Release areas and visit counts
match exactly. Other values match to within 1e-9 (Flow-Py) or 1e-5 (wind
shelter): Go's maths library rounds the last bit differently from numpy's.

| | Original | Port | Speed-up | Test coverage |
|---|---|---|---|---|
| Flow-Py runout, 22 test cases | 5.3 min | Go: 1.7 s on 1 core, 0.53 s on 8 | **186x**, 608x | 99.5% |
| PRA, 1000 x 1000 DEM | 113 s | numpy: 47 s | 2.4x | 98% |

- `flowpy/`: Flow-Py's avalanche runout routing in **Go**. A 20 km map chunk
  with 214,000 release cells takes a minute on 8 cores. The original would
  take about 6 hours.
- `ates_model/pra.py`: AutoATES's potential release areas in **numpy**. Most
  of its time goes on one quantile; that's the next speed-up.

How they're tested:
- **Golden cases:** 47 cases (24 for Flow-Py, 23 for PRA), computed by the
  original code: [tests/golden](tests/golden/README.md).
- **Property tests:** results combine across release sets, and don't change
  with a height shift, a rotation or the worker count.
- **Benchmarks:** every timed run is checked against the original too:
  [tests/oracle/BENCHMARKS.md](tests/oracle/BENCHMARKS.md).
- **Fuzzing and mutation testing:** random terrain against the original,
  Go's native fuzzer, and mutants of both ports. They found one PRA bug:
  [tests/oracle/FUZZING.md](tests/oracle/FUZZING.md).

## How it's tested

A model is scored only on terrain it didn't train on.

- **kNNDM blocks** (the main score). Every area is cut into drainage
  basins of about 2 km². The basins are grouped into 5 folds by k-fold
  nearest-neighbour distance matching ([Linnenbrink et al.
  2024](https://gmd.copernicus.org/articles/17/5897/2024/)). It picks the
  grouping whose test pixels are as far from the training pixels as the
  map's pixels are from labelled terrain, so the test is as hard as the
  real job. Training pixels within 1 km of a test pixel are dropped, so
  neighbourhood features and zones drawn across a basin line don't leak.
- **Two-stage model.** Every first-stage prediction the second stage
  learns from comes from a model that never saw that pixel. This takes an
  inner cross-validation inside each fold.
- **Expert maps**: Bow Summit and Connaught Creek, test-only (above).
- **Whole areas** and **cross-region** folds, for comparison.

## Running it

Needs [uv](https://docs.astral.sh/uv/), GDAL (`gdalwarp`, `gdal2tiles.py`)
and Go 1.26.

```bash
uv sync
# Training table (fetches MRDEM and WorldCover; a few minutes).
ATES_DATA=path/to/ates uv run python -m ates_model build
# Cross-validated scores, then the two-stage model.
uv run python -m ates_model evaluate --models gbm --folds knndm
uv run python -m ates_model.stack out/run1
uv run python -m ates_model.calibrate out/run1/oof-stack.npz
# Expert-map test (downloads the OSF data).
uv run python -m ates_model.mapping train out/final
uv run python -m ates_model.external out/final/model.pkl
# Map tiles for ski-conditions.
uv run python -m ates_model.mapping predict out/final out/final/web sea-to-sky:49.30,-123.60,50.60,-122.40
# Release area and runout tiles (AutoATES PRA and Flow-Py), from the map's cached elevation.
uv run python -m ates_model.runout_map out/runout out/runout/web sea-to-sky:49.30,-123.60,50.60,-122.40
# Tests.
uv run pytest --cov && (cd flowpy && go test ./...)   # fails under 80% coverage
```

`ATES_DATA` is a folder with an `index.json` and the Avalanche Canada ATES
KMZs it lists. Everything built goes in `data/` and `out/`, both
git-ignored.

## Licence and credits

GPL-3.0 (see [LICENSE](LICENSE)). The Flow-Py and PRA ports are derived
from GPL-3.0 code:
- [Flow-Py](https://github.com/avaframe/FlowPy), (c) 2020 Michael
  Neuhauser, BFW.
- [AutoATES v2.0](https://github.com/AutoATES/AutoATES-v2.0), (c) 2022
  Håvard Boutera Toft, NVE, and contributors.

Data:
- **MRDEM:** Natural Resources Canada, Medium Resolution Digital
  Elevation Model, Open Government Licence – Canada.
- **WorldCover:** ESA WorldCover 10 m 2021 v200, CC BY 4.0.
- **Expert maps:** Sykes, Toft, Haegeli and Statham (2024),
  doi:10.17605/OSF.IO/ZXJW5.
- **Labels:** Avalanche Canada ATES maps. They are used locally for
  training and not redistributed.
