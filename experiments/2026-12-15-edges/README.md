# Edge features (2026-12-15)

Follows up [the label ceiling](../2026-12-15-label-ceiling/README.md) and
[ADR 0001](../../docs/adr/0001-labels-are-the-ceiling.md).

**Question:** the label ceiling found the model's zone edges sit further
from the drawn ones than drawing error explains. Mappers draw edges on
things they can see: slope breaks, ridge crests, gully bottoms and the tree
line. Do explicit distances to those help the model place edges?

**Answer: no.** Macro F1 rises by 0.0004, and the edge bands don't improve.

## Method

`ates_model/edges.py` adds 11 features (`build --extras edges`), clipped
to ±1 km:

- **slope_dist_{20,25,30,35,40}:** signed metres to where the 90 m mean
  slope crosses that angle (+ on the steep side);
- **slope_break, slope_break_max_150:** how fast the smoothed slope changes,
  in degrees per 100 m, and its maximum within 150 m;
- **dist_channel, dist_ridge:** metres to the nearest drainage line (at
  least 45,000 m² draining through it) and to the nearest ridge line (the
  same, on the upside-down DEM);
- **hillslope_pos:** 0 on a channel, 1 on a ridge;
- **forest_edge:** signed metres to the edge of continuous forest (+ inside).

**Scoring:** a one-stage LightGBM on the cached kNNDM folds, with the same
pixels (aligned to the baseline's rows), settings and tuning as the canopy
experiment (`experiments/runner.py`). Only the features differ.

## Rerun

The code isn't merged, since the result was negative. It's on the branch
[`edge-features`](https://github.com/jacKlinc/ates-model/tree/edge-features)
(`ates_model/edges.py`, `build --extras`, `experiments/runner.py`). From a
checkout of that branch:

```bash
ATES_DATA=path/to/ates uv run python -m ates_model build --extras edges --out data/dataset-edges.npz
uv run python experiments/runner.py align data/dataset-edges.npz
uv run python experiments/runner.py score data/dataset-edges.npz out/edges   # about 10 min on 8 cores
```

The features take about 2 s per area.

## Results

Raw: [scores-edges.json](scores-edges.json), [scores-baseline.json](scores-baseline.json).

| Tuned macro F1 | All | 0–60 m | 60–150 m | over 150 m | Sea to Sky | East Columbias | Complex rated lower |
|---|---|---|---|---|---|---|---|
| baseline | 0.7954 | 0.590 | 0.775 | 0.851 | 0.760 | 0.731 | 22.4% |
| + edge features | 0.7958 | 0.588 | 0.775 | 0.851 | 0.760 | 0.722 | 22.7% |

Untuned: 0.7931 for the baseline, 0.7936 with edge features.

## What it means

1. **No gain where it was aimed.** Within 60 m of an edge, F1 is 0.588
   against 0.590. Over the whole map the gain is +0.0004, an order of
   magnitude under the +0.005 bar.
2. **Complex terrain is rated lower slightly more often:** 22.7% against
   22.4%. That is the wrong direction for the error that matters most.
3. **The model already sees this terrain.** Its slope windows (90 m to
   900 m), terrain position at three scales, local relief, drop below, and
   cover windows encode much the same information as explicit distances.
4. **This narrows ADR 0001's open question.** The model's edges sit
   further from the drawn ones than drawing error explains (the label
   ceiling). Telling the model exactly where the visible edges are doesn't
   help. So the remaining disagreement is more likely mapper judgment
   (where one mapper ends a zone and another wouldn't) than terrain the
   model can't see. That fits experts agreeing with each other at only
   0.64–0.74.

## Caveats

- **One-stage model only:** the variant didn't clear the bar.
- **One definition each.** The thresholds weren't tuned: channels at
  45,000 m², the tree line at 5 m canopy covering half of a 3 × 3 window,
  slope smoothed over 90 m. Other choices could do a little better. It's
  unlikely they would recover a gain an order of magnitude larger.
