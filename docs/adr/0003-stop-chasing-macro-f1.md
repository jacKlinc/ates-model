# ADR 0003: Treat about 0.80 macro F1 as the ceiling for these labels

- **Status:** Proposed
- **Date:** 2026-12-17

## Context

The one-stage GBM scores 0.795 tuned macro F1 on kNNDM spatial folds
(0.798 with the second stage). ADR 0001 showed that how precisely the edges
were drawn isn't the limit. Edges drawn 30–60 m off would still allow
0.93–0.97. Since then, every route to a higher score has been tried on the
same folds and pixels, against a bar of +0.005:

| Experiment | What it added | Tuned macro F1 | Change |
|---|---|---|---|
| Baseline | 57 terrain, forest and runout-proxy features | 0.7954 | |
| [Canopy](../../experiments/2026-12-15-canopy/README.md) (ADR 0002) | CHMv2 1 m canopy, added | 0.7964 | +0.0010 |
| [Edges](../../experiments/2026-12-15-edges/README.md) | distances to slope breaks, ridges, channels and the forest edge | 0.7958 | +0.0004 |
| [Runout](../../experiments/2026-12-15-runout/README.md) | AutoATES v2 PRA and Flow-Py | 0.7959 | +0.0005 |
| [ATES slope thresholds](../../experiments/2026-12-16-ates-slope/README.md) | ATES v2 Table 6 slope percentiles by forest density | 0.7957 | +0.0003 |
| [U-Net](../../experiments/2026-12-16-unet/README.md) | a model that sees shapes, averaged with the GBM | 0.8001 | +0.0047 |

**The error analysis** ([2026-12-16-error-analysis](../../experiments/2026-12-16-error-analysis/README.md))
explains why nothing moves:

- **Edges:** 63% of errors are within 150 m of a label edge.
- **The interior:** interior errors are between neighbouring classes, and
  sit mostly in mid-slope terrain.
- **Labelled differently elsewhere:** for half the interior errors, the
  most similar pixels in other areas mostly carry a different label. Only
  23% are plain model error.
- **Each map leans its own way:** 77% of interior errors lean the way their
  area leans. Correcting each area by its own labels would reach 0.819.
  Nothing recorded explains the lean. Borrowing nearby areas' lean makes
  predictions worse (0.792–0.794).

**The experts agree with each other no better:** they agree at 0.64–0.74 on
the Sykes 2024 test areas (sykes2024). ATES v2 says the rating is "an
evaluation based predominantly on expert judgement" (statham2025).

## Decision

1. **Stop adding inputs to raise macro F1.** Four kinds of new information
   each moved it by 0.001 or less. A new feature is worth testing only if an
   error analysis points to errors it would fix, and it still has to clear
   +0.005.
2. **Report the score against the ceiling.**
   - Headline: about 0.80 macro F1, where labels with edges moved 30–60 m
     score 0.93–0.97, and experts agree with each other at 0.64–0.74.
   - Always report F1 within 60 m, at 60–150 m and beyond 150 m of a label
     edge.
   - Add an ordinal measure (mean absolute class error or quadratic weighted
     kappa). That credits being one class off over being two off, which
     macro F1 doesn't.
3. **Publish confidence with the classes.** The model is least sure where
   the labels are least consistent: mean confidence is 0.50 within 60 m of
   an edge and 0.70 beyond 150 m. A severity map with a confidence layer
   shows that honestly. One class per pixel hides it.
4. **Keep the one-stage GBM as the production model.** The GBM + U-Net
   average (0.8001) is the best score. But it adds PyTorch, a separate
   raster pipeline and about 7 CPU-hours of training per seed, for +0.005.
   It loses 0.018 in the east Columbias. Revisit it if the labels change.
5. **Raise the ceiling with labels, not models.** The routes are:
   - maps drawn to one standard by one team;
   - several mappers rating the same areas, which turns disagreement into
     a measured quantity;
   - independent evidence of where avalanches run (ADR 0001, point 4).

## Consequences

- **The work moves** from features to evaluation, presentation and label
  sources.
- **The bar for new features goes up:** an error analysis comes first.
- **A higher score now needs new labels,** and they'll need their own
  ceiling test: is the new set more consistent than the old?

## Alternatives considered

- **Keep engineering features.** Rejected. Four experiments built from the
  ATES criteria and the literature each added 0.001 or less, and the error
  analysis gives no remaining target.
- **Learn each mapper's style.** Rejected. It's worth up to +0.024, but it
  can only be learned from that map's own labels, which a new area doesn't
  have.
- **Ship the GBM + U-Net average.** Deferred (point 4).
- **Smooth the predicted zones to look like drawn ones.** Not tried. It
  could make maps look more like the labels, but the label ceiling and the
  edge results suggest it would move edge pixels between classes without
  making them more right.
