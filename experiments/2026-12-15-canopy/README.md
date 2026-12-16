# Canopy from CHMv2 (2026-12-15)

Informs [ADR 0002](../../docs/adr/0002-canopy-from-open-canopy-height-maps.md).

**Question:** canopy height comes from MRDEM's surface model minus its ground
model, and both are largely built from the same radar data. Does a measured
canopy map help the model?

**Answer: no.** Neither adding CHMv2 features nor replacing the canopy with
them clears the +0.005 bar. Both leave macro F1 within 0.001 of the
baseline.

## Method

**Canopy source.** CHMv2 (Brandt et al. 2026, `research/papers/brandt2026.toml`)
is Meta and WRI's global canopy height map: about 1 m pixels, from
satellite imagery, trained against airborne lidar. Against lidar, its MAE
is 3.0 m and R² is 0.86, compared with 4.3 m and 0.53 for v1.

`ates_model/canopy.py` reads the overview closest to 5 m (about 3 m on the
ground here) and averages it onto 5 m sub-cells of each area's 30 m grid.
It then summarises the 36 sub-cells of each pixel:

- **chm_mean:** mean height;
- **chm_p90:** 90th-percentile height;
- **chm_cover:** share of sub-cells at least 5 m tall;
- **chm_gap:** share under 2 m;
- **chm_std:** spread of heights.

There are also window averages of cover over 90, 210 and 450 m, and of gap
share over 210 m.

**Variants:**

| Variant | Canopy, tree cover and release areas from | CHMv2 features |
|---|---|---|
| baseline | MRDEM DSM − DTM | none |
| add | MRDEM DSM − DTM | yes |
| replace | CHMv2 (cover ≥ 0.5 counts as trees) | yes |

"Replace" also changes everything built on tree cover: release areas, alpha,
path length, and overhead exposure.

**Scoring.** Each variant is scored with a one-stage LightGBM, default
settings, out of fold on the cached kNNDM folds (`data/folds-knndm-5-1000.pkl`).
The pixels are the same 3,630,845, rows aligned to the baseline (`align.py`),
so scores differ only by features. "Tuned" applies each fold's class
weights, chosen on the other folds (`calibrate.tuned`).

The baseline reproduces the earlier one-stage run exactly: 0.7931 untuned,
0.7954 tuned.

## Rerun

The code isn't merged, since the result was negative. It's on the branch
[`canopy-experiment`](https://github.com/jacKlinc/ates-model/tree/canopy-experiment)
(`ates_model/canopy.py`, `build --chm`, and this folder's `run.py` and
`align.py`). From a checkout of that branch:

```bash
ATES_DATA=path/to/ates uv run python -m ates_model build --chm add --out data/dataset-chm-add.npz
ATES_DATA=path/to/ates uv run python -m ates_model build --chm replace --out data/dataset-chm-replace.npz
for v in add replace; do uv run python experiments/2026-12-15-canopy/align.py data/dataset-chm-$v.npz; done
uv run python experiments/2026-12-15-canopy/run.py data/dataset.npz out/canopy/baseline
uv run python experiments/2026-12-15-canopy/run.py data/dataset-chm-add.npz out/canopy/add
uv run python experiments/2026-12-15-canopy/run.py data/dataset-chm-replace.npz out/canopy/replace
```

Downloading CHMv2 takes about 5 s per area. Each scoring run takes about
10 minutes on 8 cores when nothing else is running.

## Results

Raw: [scores-baseline.json](scores-baseline.json), [scores-add.json](scores-add.json),
[scores-replace.json](scores-replace.json).

| Tuned macro F1 | All | 0–60 m | 60–150 m | over 150 m | Sea to Sky | East Columbias | Complex rated lower |
|---|---|---|---|---|---|---|---|
| baseline | 0.7954 | 0.590 | 0.775 | 0.851 | 0.760 | 0.731 | 22.4% |
| add | 0.7964 | 0.590 | 0.776 | 0.851 | 0.757 | 0.720 | 22.0% |
| replace | 0.7954 | 0.588 | 0.773 | 0.851 | 0.756 | 0.715 | 22.3% |

Untuned: 0.7931, 0.7939 and 0.7934. Across all pixels, CHMv2 mean height
correlates with the MRDEM canopy height at 0.71.

## What it means

1. **Better canopy data doesn't move the score.** The gains are +0.001
   (add) and 0.000 (replace), well under +0.005.
2. **Nothing changes at the edges** either, where the label-ceiling run
   said the score is lost. Canopy wasn't what placed edges badly.
3. **The weak regions get slightly worse:** Sea to Sky by 0.003–0.004 and
   the east Columbias by 0.011–0.016. The east Columbias holds only 40,009
   pixels, so that is a few areas moving.
4. **Likely reasons:**
   - The MRDEM canopy and WorldCover's tree share already carry most of the
     forest signal a 30 m pixel can use. The 0.71 correlation means the
     maps disagree in detail, but the model doesn't seem to need that detail.
   - CHMv2's imagery may not match the dates of the hand-drawn maps. It
     uses Maxar's Vivid2 mosaic, spanning 2018–2020 according to the CHMv1
     paper (`tolan2024`). That would cost where logging, fire or regrowth
     happened between the imagery and the maps.

## Caveats

- **One-stage model only.** The two-stage model wasn't run, because neither
  variant cleared the bar.
- **Overviews, not full resolution.** CHMv2 was read from about 3 m
  overviews. Gaps and edges narrower than about 3 m are averaged away.
  Full 1 m resolution would mean about 80 billion pixels over the network.
- **The ETH 10 m map wasn't tested.** Its download links have moved, and
  CHMv2 is the more accurate map.
- **No expert-map check.** Bow Summit and Connaught weren't scored. ADR
  0002 named Connaught as where canopy should matter most, so that is the
  one open question. A gain there alone wouldn't justify adopting CHMv2,
  given the results above.
