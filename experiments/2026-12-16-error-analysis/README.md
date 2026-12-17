# Where the model goes wrong (2026-12-16)

**Question:** canopy, edge and runout features each moved macro F1 by 0.001
or less. Before engineering more features, where are the errors, and how
much of them could a feature fix?

**Answer:** the interior errors (over 150 m from a label edge) that a
feature could plausibly fix come from two sources:

- **Mid-slope terrain.** It has 29% of interior pixels and 65% of interior
  errors.
- **How each area was labelled.** 77% of interior errors lean the same way
  as their area's overall bias.

ATES v2's own GIS thresholds describe mid-slope terrain in a way the model's
features don't. That gives the first feature to build.

## Method

This record re-examines the out-of-fold predictions of the baseline
one-stage GBM, tuned per fold as in every experiment. There is no new
training.

- `analyse.py` writes aggregate tables to [analysis.json](analysis.json).
- `error_maps.py` draws the areas with the most interior errors. It writes
  to `out/error-maps`, which stays local because the maps show labels.

## Findings

**1. Most error is at the edges, but the interior is the learnable part.**

| Distance to label edge | Share of pixels | Share of errors | Error rate | Macro F1 |
|---|---|---|---|---|
| 0–60 m | 17% | 38% | 41% | 0.590 |
| 60–150 m | 20% | 25% | 23% | 0.775 |
| over 150 m | 63% | 37% | 11% | 0.851 |

ADR 0001 shows the edge errors are mostly how consistently mappers draw
boundaries. The interior is where the labels are clear and the model still
gets one pixel in nine wrong.

**2. Interior errors are between neighbouring classes, and challenging
terrain is the problem.**

- 66% of interior errors are simple versus challenging, split evenly
  between the two directions.
- 33% are challenging versus complex.
- Under 1% skip a class.

Half of interior errors (49%) come with a probability over 0.7. The model
is often confidently wrong.

**3. Mid-slope terrain holds two thirds of the interior error.** Error by
the mean slope within 450 m:

| Mean slope within 450 m | Share of interior pixels | Error rate |
|---|---|---|
| 0–15° | 59% | 3–9% |
| 15–20° | 12% | 21% |
| 20–25° | 9% | 31% |
| 25–30° | 8% | 20% |
| 30° and over | 12% | 5–11% |

Terrain with a mean of 15–30° holds 29% of interior pixels and 65% of
interior errors (F1 0.763). Release-area share within 450 m and alpha tell
the same story: mixed terrain is hard, and clearly flat or clearly steep
terrain is easy. Forest matters less. Error rises from 9–12% to 17% under
canopy taller than 15 m, and to 15% more than 300 m below treeline, but
these hold few pixels.

**4. ATES v2 defines mid-slope terrain by slope percentiles, which the model
doesn't have.** ATES v2's GIS thresholds (statham2025, Table 6, from Campbell
and Gould 2013) rate a zone from the distribution of its slopes, separately
for each forest density. For example:

- simple, open forest: 90% of slopes ≤ 20° and 99% ≤ 25°;
- challenging, open forest: 90% ≤ 30° and 99% ≤ 40°;
- gladed and dense forest each have their own thresholds.

The model has slope means, maxima and standard deviations over several
windows, and one "share of slope ≥ 35°". It has no percentiles, no shares
below 20, 25 or 30°, and nothing split by forest density. For flat or
steep terrain the mean is enough. In mixed terrain, the tail of the
distribution decides the class.

**5. Each area's labelling style is the largest single effect.**

- **Areas lean consistently.** The interior signed bias (prediction minus
  label) runs from −0.12 to +0.22 classes across the 10th to 90th
  percentile of areas. 77% of interior errors go in the direction of their
  area's bias.
- **Upper bound:** fitting class weights to each area's own labels lifts
  macro F1 to 0.819 (+0.024), and interior F1 to 0.883. A feature can
  recover this only if it captures why areas differ. That could be when the
  area was mapped, by which standard (the Zoning Model or v2's thresholds),
  or by which project.
- **Errors bunch up in some areas.** The worst quarter of areas holds 78%
  of interior errors and 57% of interior pixels.

**6. Half the interior errors are terrain labelled differently elsewhere.**
For each interior pixel, I looked at its 25 nearest neighbours in feature
space from other areas, and counted how many share its label:

- correctly predicted pixels: 88% share their label;
- wrongly predicted pixels: 33%;
- for 49% of the errors, fewer than 30% of neighbours share the label.

With the current features, those pixels look like terrain that other areas
label differently. It's either convention, or information the features lack.

Only 23% of errors have most neighbours agreeing with their label. That
share, plain model error, is the most that tuning or capacity can fix.

**7. Mapping scale explains edge error, not interior error.**

- Areas drawn as large generalised zones (top quarter by mean zone size,
  about 4 km²) are 84% correct overall, against 75% for finely drawn areas
  (about 0.3 km²).
- Interior accuracy is the same for both (0.89 vs 0.88).
- The worst area (369, 51% correct) was drawn as a few broad zones, which
  the model splits slope by slope. It's an outlier.

## The eight ATES v2 criteria, and what the model has for each

| Criterion | Features now | Gap |
|---|---|---|
| Slope angle and forest density | slope mean, max and std; share ≥ 35°; canopy and land cover | **Table 6's slope percentiles per forest density** |
| Starting zone size and density | release share at 210–1500 m; release above | covered |
| Runout zone | alpha, path length, distance to release; Flow-Py tested (#13) | covered |
| Terrain traps | curvature, TPI; channels tested (#11) | cliffs and trees below a path, partly |
| Slope shape | curvature (one scale), TPI | how convoluted the terrain is, across scales |
| Frequency and magnitude | none (path size only) | no open data; forest trimlines may be a proxy |
| Exposure | none | **needs a route** |
| Route options | none | **whether exposure can be avoided within a zone** |

## Features to build, in order

1. **Table 6 slope-distribution features** (about a day). Shares of slope
   ≤ 20, 25, 30, 35, 40 and 45°, and the 90th and 99th percentiles, over
   90–450 m windows. Each is computed both for all terrain and within open,
   gladed and dense forest. This targets mid-slope terrain, which has 65% of
   interior errors. It also encodes the class definition itself, rather than
   a guess at what the mappers saw.
2. **Mapping provenance** (analysis first). Check whether the KMZs carry
   dates, projects or standards that explain each area's bias. The upper
   bound is +0.024. If provenance explains it, the model can be told which
   standard a map follows, or trained on one standard only.
3. **Route options** (several days). Within a window, the least exposure
   needed to cross or leave the terrain, using release and runout as the
   cost. This targets simple versus challenging, where "can you avoid it"
   is the defining difference.
4. **Slope shape across scales** (half a day). Curvature variance and
   roughness over 90–450 m. This targets challenging versus complex.

**Not on the list:** channels, terrain traps from flow, physical runout and
better canopy data. Each was already tested at 0.001 or less (#10, #11,
#13).

## Follow-up: mapping provenance (2026-12-17)

**Question:** finding 5 puts the upper bound for knowing each area's
labelling style at +0.024. Does anything recorded about how an area was
mapped explain that style?

**Answer: no.** Nothing in the KMZs explains it, and borrowing nearby areas'
style makes predictions worse. The style belongs to each map.

**1. The KMZs hold no provenance.**

- There are no dates, authors, projects or ATES version.
- The zone descriptions are the same ATES v1 text on nearly every area
  (for example, "No glacier travel" for simple terrain). The trip planner
  adds that text, not the mapper.

**2. How the zones were drawn doesn't predict the bias**
([provenance.py](provenance.py), [provenance.json](provenance.json)).

- **Descriptors tried:** the area id (likely creation order), number of
  zones, vertex spacing, the share of axis-aligned edges, and the counts of
  avalanche paths, decision points, access routes and points of interest.
- **No raster-converted outlines:** none of the areas has
  raster-converted outlines (median axis-aligned share 3%).
- **No descriptor predicts the signed bias:** the strongest |ρ| is 0.14.
- **Together they do worse than the mean:** a leave-one-area-out linear fit
  on all of them predicts the bias worse than the mean does (R² −0.08).
- **Access routes track accuracy instead:** areas with more of them are
  more accurate (ρ 0.33). That probably means well-travelled, carefully
  mapped areas, not a difference in standard.

**3. Neighbouring areas lean slightly the same way.**

- An area's bias correlates with the mean bias of its 5 nearest areas
  (about 32 km away): ρ = 0.29, against 0.17 for the 95th percentile of
  shuffled areas.
- That fits regional mapping teams, but it explains only about 8% of the
  variance.

**4. Borrowing neighbours' style hurts**
([neighbour_weights.py](neighbour_weights.py),
[neighbour_weights.json](neighbour_weights.json)). Class weights were fitted
on each area's nearest other areas, then applied to it. This is what a new
map could get from existing maps nearby.

| Weights | Macro F1 | Interior F1 |
|---|---|---|
| Per fold (baseline) | 0.7954 | 0.851 |
| From 3 nearest areas | 0.7918 | 0.847 |
| From 5 nearest areas | 0.7930 | 0.848 |
| From 10 nearest areas | 0.7942 | 0.848 |
| Each area's own labels (oracle) | 0.8189 | 0.883 |

**So the +0.024 can't be reached.** It's specific to each map, so a model
can learn it only from that map's own labels. This also removes item 2
from the list of features to build. Item 1, the Table 6 slope features, was
tested separately: +0.0003 ([experiments/2026-12-16-ates-slope](../2026-12-16-ates-slope/README.md)).
