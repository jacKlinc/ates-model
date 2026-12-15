# ADR 0001: Treat the labels, not the DEM, as what limits the score

- **Status:** Proposed. Label ceiling measured 2026-12-15: drawing precision is **not** the limit (see Results).
- **Date:** 2026-12-15

## Context

The two-stage model scores 0.800 macro F1 on the kNNDM folds, and recent
changes have only added fractions of a point. There are two explanations
for the plateau:

1. **Input precision.** MRDEM is 30 m, which may blur gullies, cliff
   bands and narrow paths.
2. **Label precision.** The labels are hand-drawn polygons, burnt onto a
   30 m grid.

The evidence points to the labels:

- **Experts disagree about as much as the model does.** Three experts
  mapping the same ground agree at 0.64–0.74 macro F1 (Sykes et al. 2024).
  At Bow Summit the model agrees with each expert (0.741) as closely as the
  experts agree with each other (0.739).
- **The error sits on the edges.** Within 60 m of a drawn zone edge (2
  pixels), F1 is 0.58. Beyond 150 m it is 0.84. Those 0–60 m pixels are 17%
  of the total, and they cost the most.
- **The model already works coarser than 30 m.** Training samples every
  second pixel, 60 m apart (`dataset.py`). The second stage looks at
  averages over 300 m, 660 m and 1.3 km (`stack.py`).
- **Finer DEMs didn't help AutoATES.** At Connaught Creek, Sykes et al.
  (2024) ran AutoATES on lidar, stereo photogrammetry and national
  topographic DEMs at 5–26 m. Accuracy was 74.5% ± 1% for all of them.
- **Finer free elevation data doesn't exist where it matters.** All free
  satellite DEMs are 30 m or coarser: Copernicus GLO-30, AW3D30 and SRTM.
  Aircraft lidar is the only finer ground model. LidarBC flies mainly
  flood-prone areas, so it covers valley floors, not the avalanche terrain
  above them. Alberta lidar is mostly licensed. Paid satellite stereo
  measures the tree tops, not the ground.

## Decision

1. **Stop pursuing finer elevation data**, unless the resolution test below
   shows the score is sensitive to it.
2. **Measure the label ceiling and report it next to every score.**
3. **Make evaluation and training aware of the edges.**
4. **Track independent labels from Sentinel-1 avalanche debris as research**,
   not as a commitment.

## Experiments

These run on the existing cache with no new data.

### Resolution test (decides point 1)

Rebuild the features from MRDEM resampled to 60 m and 90 m, retrain, and
score on the same folds.

| Drop in F1 from 30 m to 60 m | Reading |
|---|---|
| Under 0.01 | Resolution isn't the limit. Close the question. |
| Over 0.03 | Resolution matters. With no lidar over the terrain, the only option is paid satellite stereo. Above treeline, where most complex terrain is, a surface model is effectively the ground, so price stereo for the alpine only. |

### Label ceiling (point 2)

Shift every zone edge in and out by 30 m and by 60 m, then score each
shifted map against the original labels. The resulting F1 is roughly the
best a perfect model could get against labels drawn that loosely. Report it
next to every score in the README.

### Edge-aware scoring and training (point 3)

- **Scoring:** report F1 with pixels within 60 m of an edge left out, next
  to the full score. Report the edge band on its own too, as the README
  already does.
- **Training:** try weighting edge pixels down, or soft labels that blend
  neighbouring classes across an edge. Keep it only if F1 away from the
  edges improves, or holds steady while the edge band improves.

### Sentinel-1 debris (point 4)

Radar change detection after big storm cycles can map avalanche debris
(e.g. Eckerstorfer et al.). That shows where slides actually ran out,
independent of anyone's drawn line, which is mainly useful for the
overhead-exposure and runout boundaries.

Open questions:

- Is the radar coverage frequent enough over the Sea to Sky and the
  Rockies?
- How often does wet snow or radar shadow on steep slopes hide debris?
- How should runout extent map to ATES classes?

## Results

### Label ceiling (2026-12-15)

Full record: [experiments/2026-12-15-label-ceiling](../../experiments/2026-12-15-label-ceiling/README.md).

`python -m ates_model.ceiling` scores the burnt labels of all 175 areas
against copies of themselves with the edges moved. Two kinds of move:

- **shift:** the whole map moved d metres in each of 8 directions;
- **wobble:** a smooth random displacement field with an RMS of d metres,
  varying over about 300 m.

Pixels are sampled every 60 m, and the bands are distance from the
original edges. The model's row is the two-stage out-of-fold result
(`out/run11`).

| Labels vs moved labels | Macro F1 | 0–60 m | 60–150 m | over 150 m |
|---|---|---|---|---|
| wobble 15 m | 0.989 | 0.927 | 1.000 | 1.000 |
| wobble 30 m | 0.967 | 0.786 | 0.996 | 1.000 |
| wobble 60 m | 0.935 | 0.655 | 0.948 | 1.000 |
| wobble 90 m | 0.908 | 0.596 | 0.880 | 0.999 |
| shift 30 m | 0.954 | 0.687 | 1.000 | 1.000 |
| shift 60 m | 0.936 | 0.613 | 0.973 | 1.000 |
| shift 90 m | 0.895 | 0.545 | 0.856 | 1.000 |
| **Model** (stage 1 / two-stage) | 0.793 / **0.798** | 0.584 / 0.582 | 0.766 / 0.767 | 0.850 / 0.859 |

What it shows:

1. **Edges drawn 30–60 m off would cap the score at 0.93–0.97, not 0.80.**
   Drawing precision explains only about a quarter of the gap.
2. **The model's edges are off by more than any plausible drawing error.**
   Within 60 m it does about as well as labels moved 90 m (0.58).
   At 60–150 m it scores 0.77, where 90 m of movement still gives 0.88.
   Either the model places edges badly, or the mappers' judgment of
   where a zone ends varies over 100 m or more. The latter fits experts
   agreeing at only 0.64–0.74, and this test can't tell the two apart.
3. **Edges still cost the most.** If the model were perfect within 150 m
   of an edge, F1 would be 0.931. If it were perfect beyond 150 m
   instead, F1 would be 0.866.
4. **The second stage doesn't blur edges.** Stage 1 and stage 2 score the
   same within 150 m. The second stage's whole gain is in the interior.

What changes:

- **Point 3 is narrowed.** Weighting edge pixels down, or soft labels, was
  meant to stop the model fitting drawing noise. That noise is small, so
  the idea is dropped. Reporting F1 with the edge band left out stays.
- **Edge placement becomes the main target.** The features that locate a
  zone edge on the ground are tree line, forest gaps, slope breaks and
  runout ends. That makes ADR 0002 (canopy) the next experiment.
- **No retrain from this result.** Nothing in it supports a training
  change on its own.
- **Report the ceiling next to the headline.** "0.80, against about 0.93–0.97
  if the edges were drawn 30–60 m off" is the honest version.

### Edge features (2026-12-15)

Explicit distances to slope breaks, ridges, channels and the forest edge
didn't help: +0.0004 macro F1, and no change within 60 m of an edge
([experiment](../../experiments/2026-12-15-edges/README.md)). With the
visible edges handed to the model, its edges still don't match the drawn
ones. That points to mapper judgment rather than unseen terrain, and ties
the plateau more firmly to the labels.

## Consequences

- Effort moves from inputs to measurement. Gains may show up as a better
  explained score more than as a higher one.
- The README's headline gets context: "0.80 against a ceiling of about X"
  is a more honest claim than "0.80".
- If the resolution test fails (F1 drops more than 0.03), point 1 is
  reversed. That is the only result that reopens the precision question.

## Alternatives considered

- **Paid satellite stereo (WorldView, Pléiades) at 0.5–2 m.** Rejected for
  now: it is expensive per area, it measures the tree tops, and it can't
  fix label edges. It is the fallback only if the resolution test fails.
- **Aircraft lidar (LidarBC).** Rejected: it is flown mainly over
  flood-prone valley floors, not the avalanche terrain above them.
- **Copernicus EEA-10 (10 m).** Not available outside Europe.
- **Super-resolution of the DEM.** Rejected: it invents detail the labels
  can't verify.
