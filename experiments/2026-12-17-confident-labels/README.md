# Train on the pixels mappers were confident about (2026-12-17)

**Question:** Markov et al. (2025) trained an ATES classifier on isolated
polygons drawn only where the expert was confident, leaving class
boundaries out. Our labels are continuous maps, so distance from a drawn
edge is the nearest stand-in for confidence. Does training mostly on
confident pixels help?

**Answer:** a small gain against independent experts, smaller than the
first run suggested.

- **Against Avalanche Canada's labels: slightly worse.** Cross-validated
  macro F1 drops by 0.0015.
- **Against independent experts: slightly better, on average over four
  seeds.** For the most likely class, agreement rises by 0.004 at Bow
  Summit and 0.010 at Connaught Creek. It rises in 7 of 8 seed pairs.
- **The F1-tuned setting barely moves** (+0.003 at each site, and
  Connaught is mixed across seeds). The first seed's +0.022 at Connaught
  was mostly luck: reseeding the baseline alone moves it by 0.012.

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

- **With seed 0, every setting improves at both sites,** including the
  F1-tuned settings (the seeds below temper this). At Connaught, the tuned version scores 0.635 against each
  expert, up from 0.619.
- **The Connaught over-rating shrinks.** There the experts rate forested,
  roughly 28° runout terrain as simple. Simple terrain rated higher drops
  from 82% to 78%.
- **Complex is still never rated simple.**

**Four seeds, paired.** `train_final.py --seed N` reseeds the row sample
and LightGBM, and `--unweighted` trains the baseline with the same seed.
Seed 0 is the run above. Full tables: [seeds/](seeds/).

| Macro F1 vs each expert | Seed 0 | Seed 1 | Seed 2 | Seed 3 | Mean |
|---|---|---|---|---|---|
| Bow Summit, most likely class: baseline | 0.741 | 0.736 | 0.732 | 0.740 | 0.737 |
| Bow Summit, most likely class: A | 0.747 | 0.739 | 0.740 | 0.739 | **0.741** |
| Bow Summit, tuned for F1: baseline | 0.740 | 0.734 | 0.733 | 0.735 | 0.736 |
| Bow Summit, tuned for F1: A | 0.745 | 0.736 | 0.739 | 0.736 | **0.739** |
| Connaught Creek, most likely class: baseline | 0.580 | 0.578 | 0.590 | 0.589 | 0.584 |
| Connaught Creek, most likely class: A | 0.602 | 0.583 | 0.594 | 0.596 | **0.594** |
| Connaught Creek, tuned for F1: baseline | 0.619 | 0.626 | 0.627 | 0.626 | 0.625 |
| Connaught Creek, tuned for F1: A | 0.635 | 0.624 | 0.622 | 0.628 | **0.627** |

## What it means

**Down-weighting edges trades a little agreement with Avalanche Canada's
boundaries for a little agreement with other experts.** It gives up 0.013
within 60 m of an edge and gains 0.006 in the interior. Against the expert
maps, the gain is consistent in direction but about the size of seed noise.

That isn't enough on its own to change how the production model trains. It
does support ADR 0003: a change can lower cross-validated F1 against one
set of labels and still not make the map worse.

## Caveats

- **Two test areas.** Four seeds settle the seed question, not the area
  question.
- **Untuned ramp:** the 0.1 floor and 150 m ramp weren't tuned. They
  shouldn't be tuned on the expert maps, which are the only independent
  test.
