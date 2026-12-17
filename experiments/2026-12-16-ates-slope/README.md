# Slope-distribution features from ATES v2's GIS thresholds (2026-12-16)

**Question:** the error analysis
([2026-12-16-error-analysis](../2026-12-16-error-analysis/README.md)) found
65% of interior errors in mid-slope terrain, with a mean slope of 15–30°
within 450 m. ATES v2 rates that terrain by slope percentiles for each
forest density (statham2025, Table 6). The model's features have no
percentiles. Do they help?

**Answer: no.** Macro F1 rises by 0.0003, and by 0.001 in the target terrain.

## Method

`ates_model/ates_slope.py` adds 51 features, for 210, 450 and 900 m windows:

- **Overall slope:** the 90th and 99th percentile slope, and the share of
  slope at or below 20, 25, 30, 40 and 45°. (The share at 35° is already in
  the base features.)
- **For open, gladed and dense forest:** each type's share of the window,
  its 90th percentile slope, and the class Table 6 gives it.
- **Combined:** the Table 6 class averaged over the three forest types,
  weighted by how much of the window each covers.

**Forest density** is the share of 30 m pixels with canopy of at least 5 m in
the 3 × 3 neighbourhood:

- open under 0.25;
- gladed 0.25–0.75;
- dense 0.75 and over.

ATES defines density by tree spacing, which a 30 m canopy map can't
resolve.

**Scoring:** `build.py` adds the features to the baseline table at the
same pixels and row order. Scoring uses the same one-stage LightGBM, cached
kNNDM folds and per-fold tuning as the canopy, edge and runout experiments.

## Rerun

The code is on the branch
[`ates-slope-features`](https://github.com/jacKlinc/ates-model/tree/ates-slope-features).
From a checkout of it:

```bash
ATES_DATA=path/to/ates uv run python experiments/2026-12-16-ates-slope/build.py data/dataset-ates-slope.npz
uv run python experiments/runner.py score data/dataset-ates-slope.npz out/ates-slope
```

The scoring takes about 15 minutes on 8 cores with free memory. The table is
1.7 GB.

## Results

Raw: [scores-ates-slope.json](scores-ates-slope.json), [scores-baseline.json](scores-baseline.json).

| Tuned macro F1 | All | 0–60 m | 60–150 m | over 150 m | Sea to Sky | East Columbias | Complex rated lower |
|---|---|---|---|---|---|---|---|
| Baseline | 0.7954 | 0.590 | 0.775 | 0.851 | 0.760 | 0.731 | 22.4% |
| + ATES slope features | 0.7957 | 0.588 | 0.774 | 0.852 | 0.758 | 0.728 | 21.8% |

Untuned: 0.7931 for the baseline, 0.7939 with the slope features.

On folds 0–2, the interior mid-slope terrain the features target scores
0.778, against 0.777 for the baseline.

## What it means

**The model already had this information.** Slope means, maxima and
standard deviations over 90–900 m windows carry nearly everything the
percentiles do. Mid-slope terrain is hard because similar terrain is
labelled differently in different areas (finding 6 of the error analysis),
not because the slope distribution is hidden from the model.

**Not tested:** numeric forest density, from CHMv2 cover with soft classes.
It's implemented on the branch (`build.py --chm`). Since the slope
distribution itself added nothing, it wasn't run.
