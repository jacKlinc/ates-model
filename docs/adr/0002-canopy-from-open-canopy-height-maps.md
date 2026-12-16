# ADR 0002: Take canopy from an open canopy height map, not MRDEM DSM minus DTM

- **Status:** Rejected, 2026-12-15. CHMv2 added or replacing the canopy left macro F1 within 0.001 of the baseline ([experiment](../../experiments/2026-12-15-canopy/README.md)).
- **Date:** 2026-12-15

## Context

Forest density is one of the main ATES criteria. In the model, canopy
height is MRDEM DSM minus DTM (`features.py`, `compute`). That one layer
drives more than the forest features:

- **`canopy_h` and `cover_*`.** Canopy over 5 m (`OPEN_CANOPY_M`) counts as
  trees, and cover is averaged over several windows.
- **Release areas.** A slope of 30–50° is a release cell only where tree
  cover is under 0.5 (`features.py:135`). So canopy errors spread into the
  release-area share, alpha angle, path length and overhead-exposure
  features.

**Why it's weak:** in the mountains, MRDEM's surface and ground models are
largely built from the same Copernicus GLO-30 radar data. The ground model
is derived from the surface model, not measured on its own. Their
difference is closer to a modelled guess than a measurement, and a 30 m
pixel can't show glades, gaps or paths cut through the trees.

**Where it shows:** the model's biggest disagreement with the experts is on
forest. At Connaught Creek the experts call a lot of forested runout
terrain around 28° simple, and the model calls it challenging.

## Decision

Evaluate two open canopy height maps as replacements for, or additions to,
DSM minus DTM. Adopt whichever wins on the criteria below.

| Map | Resolution | Source | Licence (to confirm) |
|---|---|---|---|
| **Meta/WRI global canopy height** (Tolan et al. 2024) | 1 m | Maxar satellite photos, trained against aircraft lidar | CC BY 4.0 |
| **ETH global canopy height** (Lang et al. 2023) | 10 m, year 2020 | Sentinel-2 and GEDI | CC BY 4.0 |

The grid stays at 30 m. The 1 m map's value is the detail **inside** each
30 m pixel, so aggregate it to per-pixel statistics:

- mean and 90th-percentile height;
- share of the pixel over 5 m (canopy cover);
- gap share, and gap size or spacing (glades versus thick timber);
- the existing window averages (`cover_90`, etc.), computed from the new
  cover.

## Evaluation

1. **Ablation:** score each of these on the kNNDM folds:
   - (a) current features;
   - (b) DSM minus DTM replaced by each map;
   - (c) both kept, so the model chooses.

   Use the same folds and seeds as the 0.800 run.
2. **Expert maps:** score Bow Summit and Connaught separately. Connaught is
   where forest matters most.
3. **Release areas:** compare release-area maps from old and new canopy on
   a few areas by eye. Check that paths cut through trees now appear as
   open release or runout.
4. **Adopt if** macro F1 improves by at least 0.01 on the folds, or
   Connaught improves without the folds getting worse. Watch the
   "complex rated lower" rate too: it must not rise.

## Result (2026-12-15)

Run with **CHMv2** (Brandt et al. 2026), the successor to the Meta map named
above: it is more accurate against lidar and keeps canopy edges and gaps.
The ETH map wasn't tested: its download links have moved.

| Tuned macro F1, one-stage | All | 0–60 m from an edge | Complex rated lower |
|---|---|---|---|
| Baseline (MRDEM DSM − DTM) | 0.7954 | 0.590 | 22.4% |
| CHMv2 features added | 0.7964 | 0.590 | 22.0% |
| CHMv2 replacing the canopy | 0.7954 | 0.588 | 22.3% |

Neither variant meets the adoption bar, so the canopy stays MRDEM DSM − DTM.
Full record: [experiments/2026-12-15-canopy](../../experiments/2026-12-15-canopy/README.md).

## Risks

- **Mismatched dates.** Meta's photos span several years, ETH is 2020, and
  the Avalanche Canada maps have their own dates. Logging, fire and new
  growth will disagree in places. Before any adoption, check burn areas
  (e.g. recent BC fires) by eye.
- **Model error.** Both maps are predictions from imagery, not lidar. They
  are known to underestimate tall forest and to struggle on steep, shaded
  slopes. They are still likely better than a radar-derived difference.
- **Size.** 1 m tiles over both regions are large. Aggregate them to 30 m
  statistics once, cache the result in `data/cache`, and don't keep the
  raw tiles.
- **Release-area definition.** Changing the canopy changes what counts as
  a release cell. `OPEN_CANOPY_M` and the 0.5 cover threshold may need
  retuning, and the PRA port goldens must not be touched. Those test the
  port, not this feature.

## Alternatives considered

- **Aircraft lidar canopy heights (LidarBC).** Rejected: it is flown mainly
  over flood-prone valley floors, so it misses the forested slopes and
  runouts that matter here. Where it overlaps a slope's lower edge, it
  could still spot-check the adopted map.
- **Sentinel-2 indices (e.g. NDVI) alone.** Cheap, but they measure
  greenness, not height or density. Possible as an extra feature next to
  canopy height.
- **GEDI or ICESat-2 laser shots used directly.** Too sparse to map from.
  Useful for checking whichever map is adopted.
