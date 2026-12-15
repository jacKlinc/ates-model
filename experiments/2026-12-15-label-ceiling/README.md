# Label ceiling (2026-12-15)

Informs [ADR 0001](../../docs/adr/0001-labels-are-the-ceiling.md).

**Question:** the model is stuck at 0.80 macro F1, and most of its error sits
near the hand-drawn zone edges. Is imprecise drawing of those edges what
holds it there?

**Answer: no.** Edges drawn 30–60 m off would cap the score at 0.93–0.97.

## Method

`python -m ates_model.ceiling` burns each area's ATES zones onto its 30 m
grid. It then scores those labels against copies of themselves with the
edges moved:

- **shift:** the whole map moved d metres north, south, east and west;
- **wobble:** a smooth random displacement field with an RMS of d metres,
  varying over about 300 m, with 2 seeds.

Confusion matrices are pooled over all areas. Pixels are sampled every
60 m, as in training. Bands are distance from the original edges.

`model_bands.py` scores the model's out-of-fold predictions in the same
bands. It also computes what F1 would be if the model were perfect near the
edges, or in the interior.

## Rerun

```bash
ATES_DATA=path/to/ates uv run python -m ates_model.ceiling --workers 4   # about 75 s on 4 cores
uv run python experiments/2026-12-15-label-ceiling/model_bands.py out/run11 data/dataset.npz
```

## Run on

- **Code:** `ates_model/ceiling.py` as committed in 9766a23.
- **Labels:** 175 Avalanche Canada ATES areas; none failed to build.
- **Model:** the two-stage LightGBM, out-of-fold on the kNNDM folds
  (`out/run11`, 2026-12-14). This is the 0.798 run behind the README's
  0.800. Training table: 3,630,845 pixels, 57 features from 30 m MRDEM,
  sampled every 60 m.

## Results

Raw: [ceiling.json](ceiling.json), [model_bands.json](model_bands.json).

| | Macro F1 | 0–60 m | 60–150 m | over 150 m |
|---|---|---|---|---|
| wobble 15 m | 0.989 | 0.927 | 1.000 | 1.000 |
| wobble 30 m | 0.967 | 0.786 | 0.996 | 1.000 |
| wobble 45 m | 0.951 | 0.707 | 0.978 | 1.000 |
| wobble 60 m | 0.935 | 0.655 | 0.948 | 1.000 |
| wobble 90 m | 0.908 | 0.596 | 0.880 | 0.999 |
| shift 30 m | 0.962 | 0.741 | 1.000 | 1.000 |
| shift 60 m | 0.926 | 0.593 | 0.946 | 1.000 |
| shift 90 m | 0.892 | 0.539 | 0.850 | 1.000 |
| **Model, stage 1** | 0.793 | 0.584 | 0.766 | 0.850 |
| **Model, two-stage** | **0.798** | 0.582 | 0.767 | 0.859 |
| Share of pixels | | 17% | 20% | 63% |

What the two-stage model would score if it were perfect:

| Perfect where | Macro F1 |
|---|---|
| within 150 m of an edge | 0.931 |
| beyond 150 m | 0.866 |

## What it means

1. **Drawing precision explains only about a quarter of the gap** between
   0.80 and 1.0.
2. **The model's edges are off by more than drawing error.**
   - Within 60 m of an edge, it does as badly as labels moved 90 m.
   - At 60–150 m it trails even that: 0.77 against 0.88.
   - Either the model places edges badly, or mappers disagree about where a
     zone ends by 100 m or more (experts agree at only 0.64–0.74). This
     test can't separate the two.
3. **Edges are still where the score is lost.**
4. **The second stage doesn't blur edges.** Its gain is all in the interior.

## Caveats

- Wobble and shift model how precisely a line was drawn, not disagreement
  about the rating itself. The figures above are a ceiling on drawing
  error alone, not on all label noise.
- Shifts are along the grid's axes only: a 30 m grid can't move a map
  diagonally by exactly 60 m. An earlier version moved diagonals by a
  rounded amount (42 m for both 30 and 60 m). That bug was caught by
  `tests/test_ceiling.py` and fixed before these numbers were produced.
- Pixels with no label in the moved copy are dropped. These sit at the
  outer edges of a mapped area, where moving the map pulls in unlabelled
  ground.

## Follow-ups

- Canopy features from open canopy height maps, to place zone edges better
  (ADR 0002).
- Resolution test, resampling MRDEM to 60 m and 90 m (ADR 0001).
