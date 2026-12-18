# Model each area's mapper as biased (2026-12-18)

**Question:** Tanno et al. (2019) and Zhang et al. (2020) train a classifier
next to a per-annotator confusion model, so that the classifier learns the
consensus. If each area's mapper is an annotator, does modelling their bias
explicitly help? The error analysis found 77% of interior errors lean the
way of their area's bias.

**Answer:** no clear gain.

- **Against Avalanche Canada's labels: worse.** Cross-validated macro F1
  drops by 0.002, all of it in the interior.
- **Against independent experts: mixed.** Bow Summit is flat. Connaught
  Creek rises, by about as much as edge weighting does (see
  [confident labels](../2026-12-17-confident-labels/)). That's one seed,
  against a baseline that moves 0.012 with the seed.

## Method

Each area's bias is two numbers, measured on interior pixels (over 150 m
from an edge) against the baseline's out-of-fold probabilities:

- `bias_ge2`: share labelled challenging or complex, minus predicted;
- `bias_ge3`: share labelled complex, minus predicted.

Across the 175 areas, `bias_ge2` runs from −0.32 to +0.09 (5th to 95th
percentile), and `bias_ge3` from −0.12 to +0.09.

The GBM trains with both as features, so mapper leniency can go there
rather than into terrain features. Prediction sets both to 0, a mapper who
agrees with the model on average.

- `run.py`: the one-stage GBM, on the usual folds and pixels.
- `train_final.py`: the two-stage model (as `mapping.train` does), with
  bias features. Its out-of-fold stage-1 predictions also use bias 0.
- `neutral.py`: the GBM subclass that fills in bias 0 when the features are
  missing, so `ates_model.external` can run it unchanged:

```
PYTHONPATH=experiments/2026-12-18-mapper-bias uv run python -m ates_model.external out/mapper-bias-final/model.pkl
```

## Results

**Cross-validated, against Avalanche Canada labels.** Raw:
[scores.json](scores.json).

| Tuned macro F1 | All | 0–60 m | 60–150 m | over 150 m | Complex rated lower |
|---|---|---|---|---|---|
| Baseline | 0.7954 | 0.590 | 0.775 | 0.851 | 22.4% |
| Mapper bias | 0.7932 | 0.592 | 0.781 | 0.842 | 22.3% |

**Expert maps, two-stage model, macro F1 against each expert.** Full table:
[external.md](external.md). The seed-0 baseline and the four-seed baseline
mean come from the confident-labels record.

| | Bow Summit, most likely class | Bow Summit, tuned for F1 | Connaught Creek, most likely class | Connaught Creek, tuned for F1 |
|---|---|---|---|---|
| Experts vs each other | 0.739 | | 0.637 | |
| Baseline, seed 0 | 0.741 | 0.740 | 0.580 | 0.619 |
| Baseline, mean of four seeds | 0.737 | 0.736 | 0.584 | 0.625 |
| Mapper bias, seed 0 | 0.739 | 0.739 | 0.597 | 0.625 |
| Edges down-weighted, mean of four seeds | 0.741 | 0.739 | 0.594 | 0.627 |

## What it means

**The interior drop is expected.** Test areas have their own bias, and a
neutral-mapper prediction matches them less well than one that has learnt
the average bias. That's the design, not a bug, but it means
cross-validation can't reward this model.

**The expert maps don't reward it clearly either.** Connaught improves,
Bow Summit doesn't, and the size is within seed noise. Two scalars per area
may also be too coarse: bias in this data is partly spatial (neighbouring
areas share it, ρ 0.29 in the provenance analysis), and partly by terrain
type (Connaught's over-rating is in forested runout).

## Caveats

- **One seed,** two test areas.
- **Leakage at one remove:** the baseline's out-of-fold probability for a
  training area came from a model that may have trained on this run's test
  fold. Test pixels never see labels.
