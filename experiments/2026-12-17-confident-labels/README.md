# Train on the pixels mappers were confident about (2026-12-17)

**Question:** Markov et al. (2025) trained an ATES classifier on isolated
polygons drawn only where the expert was confident, leaving class
boundaries out. Our labels are continuous maps, so distance from a drawn
edge is the nearest stand-in for confidence. Does training mostly on
confident pixels help?

**Answer:**

- **Against Avalanche Canada's labels: slightly worse.** Cross-validated
  macro F1 drops by 0.0015.
- **Against independent experts: better at both test areas.** Agreement
  rises by 0.006 at Bow Summit and 0.022 at Connaught Creek. At Connaught,
  the version tuned for F1 reaches 0.635, level with how well the experts
  agree with each other (0.637).

## Method

`run.py` makes two variants of the one-stage GBM. They use the same folds,
pixels and settings as every experiment, and are scored on all test pixels.

- **weighted (A):** a row's weight rises linearly from 0.1 at a drawn edge
  to 1 at 150 m.
- **interior (B):** training rows within 60 m of an edge are dropped.

`train_final.py` trains the full two-stage model (as `mapping.train` does)
with A's weights. Every GBM fit is weighted. `ates_model.external` then
scores it, and the existing baseline model, against the Sykes et al.
(2024) expert maps.

## Results

**Cross-validated, against Avalanche Canada labels.** Raw:
[scores-weighted.json](scores-weighted.json),
[scores-interior.json](scores-interior.json),
[scores-baseline.json](scores-baseline.json).

| Tuned macro F1 | All | 0–60 m | 60–150 m | over 150 m | Complex rated lower |
|---|---|---|---|---|---|
| Baseline | 0.7954 | 0.590 | 0.775 | 0.851 | 22.4% |
| A: edges down-weighted | 0.7939 | 0.577 | 0.765 | 0.857 | 22.5% |
| B: confident pixels only | 0.7923 | 0.572 | 0.763 | 0.857 | 22.8% |

**Expert maps, two-stage model, against independent experts.** Full table:
[external.md](external.md).

| Macro F1, most likely class | Bow Summit, vs each expert | Bow Summit, vs consensus | Connaught Creek, vs each expert | Connaught Creek, vs consensus |
|---|---|---|---|---|
| Experts vs each other | 0.739 | | 0.637 | |
| Baseline | 0.741 | 0.770 | 0.580 | 0.559 |
| A: edges down-weighted | **0.747** | **0.779** | **0.602** | **0.580** |

- **Every setting improves at both sites,** including the F1-tuned
  settings. At Connaught, the tuned version scores 0.635 against each
  expert, up from 0.619.
- **The Connaught over-rating shrinks.** There the experts rate forested,
  roughly 28° runout terrain as simple. Simple terrain rated higher drops
  from 82% to 78%.
- **Complex is still never rated simple.**

## What it means

**The model learns the terrain better and the mappers' edges less.**
Down-weighting edges gives up some agreement with how Avalanche Canada
draws boundaries (−0.013 within 60 m). In return, it gains in the interior
(+0.006) and agrees better with three independent experts mapping terrain
the model never saw.

This is the trade ADR 0003 argues for: cross-validated F1 against one set
of labels isn't the measure of whether the map is right.

## Caveats

- **Two test areas, one training seed.** Bow Summit's +0.006 is within
  what reseeding could move. Connaught's +0.02 is larger, and every setting
  agrees.
- **Untuned ramp:** the 0.1 floor and 150 m ramp weren't tuned. They
  shouldn't be tuned on the expert maps, which are the only independent
  test.
