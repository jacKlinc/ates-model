# A U-Net on raster patches, alone and averaged with the GBM (2026-12-16)

**Question:** the canopy, edge and runout experiments left the one-stage
GBM at 0.795 tuned macro F1. Mappers draw zones as shapes, and a per-pixel
model can't see shapes. Does a model that learns from patches do better, on
its own or averaged with the GBM?

**Answer: almost.**

- **Alone:** with two seeds, the U-Net matches the GBM (0.7957 vs 0.7954).
- **Averaged with the GBM:** 0.8001 (+0.0047), the best result so far, but
  just under the +0.005 bar.

## Method

- **Inputs** (`rasters.py`): the baseline's 57 features as rasters, cropped
  to each area's labels plus 32 pixels (about 1 km) of context, and
  standardised with the training table's mean and standard deviation.
- **Folds:** each labelled pixel takes the cached kNNDM fold of its nearest
  table pixel. A pixel trains fold k only if that table pixel is in fold k's
  buffered training set. So the U-Net trains on exactly the ground the GBM
  trains on, with the same 1 km buffer.
- **Network** (`train.py`): a small U-Net, three levels down and up, width
  24, with a receptive field of about 2.7 km.
- **Training:** 96 × 96 patches centred on training pixels, batch 16, 12
  epochs of 300 steps, AdamW with a one-cycle learning rate, and
  class-weighted cross-entropy over the training pixels only. There are no
  flips or rotations, because aspect encodes compass direction. Each fold
  takes about 40 minutes on 8 CPU cores.
- **Prediction:** each held-out area is predicted in overlapping 256-pixel
  tiles. Probabilities are read at exactly the table's pixels.
- **Scoring** (`score.py`): the same pixels, folds and per-fold tuning as
  every experiment. "Average" means the GBM and U-Net probabilities averaged
  half and half.

## Rerun

The code is on the branch
[`unet-experiment`](https://github.com/jacKlinc/ates-model/tree/unet-experiment).
PyTorch is a run-time extra, so the project's dependencies don't change.

```bash
ATES_DATA=path/to/ates uv run python experiments/2026-12-16-unet/rasters.py data/unet   # 4.4 GB
T="uv run --with torch --index https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match"
for k in 0 1 2 3 4; do $T python experiments/2026-12-16-unet/train.py $k; done
for k in 0 1 2 3 4; do $T python experiments/2026-12-16-unet/train.py $k --seed 1 --out out/unet-s1; done
uv run python experiments/2026-12-16-unet/score.py out/unet,out/unet-s1 out/canopy/baseline/oof-gbm.npz
```

## Results

Raw: [scores-1seed.json](scores-1seed.json), [scores-2seeds.json](scores-2seeds.json).
These are all five folds, 3.6M pixels.

| Tuned macro F1 | All | 0–60 m | 60–150 m | over 150 m | Sea to Sky | East Columbias | Complex rated lower |
|---|---|---|---|---|---|---|---|
| GBM (baseline) | 0.7954 | 0.590 | 0.775 | 0.851 | 0.760 | 0.731 | 22.4% |
| U-Net, 1 seed | 0.7919 | 0.584 | 0.768 | 0.849 | 0.750 | 0.696 | 23.0% |
| U-Net, 2 seeds | 0.7957 | 0.586 | 0.772 | 0.853 | 0.751 | 0.701 | 22.5% |
| GBM + U-Net, 1 seed | 0.7991 | 0.592 | 0.779 | 0.855 | 0.759 | 0.715 | 21.1% |
| **GBM + U-Net, 2 seeds** | **0.8001** | 0.591 | 0.780 | 0.857 | 0.761 | 0.713 | 21.5% |

- **Untuned, the gap is the same:** the GBM scores 0.7931, the U-Net with two
  seeds 0.7930, and the average 0.7981.
- **Weighting doesn't help:** untuned, the best GBM/U-Net mix (60/40) scores
  0.7974, against 0.7972 for the even split.

## What it means

1. **A model that sees shapes reaches the same score from rasters alone.**
   With two seeds, the U-Net matches the GBM's 0.795. It makes different
   errors, so averaging the two helps everywhere except the east Columbias.
2. **The gain is small and steady, not a breakthrough.**
   - Every distance band rises by 0.002–0.006 in the average.
   - "Complex rated lower" drops by 0.9 points.
   - It's four times any input experiment's gain, but 0.0003 short of the
     bar.
3. **The east Columbias get worse:** −0.018 in the average. The U-Net is
   weak there (0.70) in every run. It's only 40,009 pixels, but it's
   consistent.
4. **It doesn't change the ceiling.** The average gains as much at the
   edges as in the interior. It doesn't fix the label inconsistency the
   error analysis found
   ([2026-12-16-error-analysis](../2026-12-16-error-analysis/README.md)).

## Caveats

- **Longer training wasn't finished.** A 24-epoch run was stopped before
  completing a fold, so it's unknown whether the U-Net was undertrained.
  The loss was still falling slowly at epoch 12.
- **Small network on a CPU.** A wider network, more seeds or augmentation
  might add a little. Two seeds added +0.001 to the average over one.
- **Severity maps:** `severity_map.py` draws the U-Net's expected severity,
  and its confidence, for one area. Those maps stay local because they show
  labels. They show the model is least sure within 60 m of a label edge.
