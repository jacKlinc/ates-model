# Release areas and runout from AutoATES and Flow-Py (2026-12-15)

**Question:** the model's release and runout features are cheap stand-ins:
open slopes of 30–50° as release areas, and alpha along the single D8 flow
path below them. Does the real thing help? That means AutoATES v2.0's
potential release areas (PRA) and Flow-Py runout, both ported in this
repo.

**Answer: no.** Macro F1 rises by 0.0005.

## Method

`ates_model/runout.py` (`build --extras runout`) runs both ports with
AutoATES v2.0's settings, as in `baselines/run_autoates.py`:

- **PRA** (`ates_model/pra.py`): forest type "pcc", from percent canopy cover
  in the 3 × 3 neighbourhood; radius 2, probability 0.5, no wind
  direction, threshold 0.15, sieve 3.
- **Flow-Py** (the Go port in `flowpy/`): alpha 25, exponent 8, flux
  threshold 3e-4, maximum energy line height 270 m, no forest friction.
  AutoATES passes zeros for friction.

**14 features:**

- continuous and binary PRA;
- wind shelter;
- share of release area within 210, 450 and 900 m;
- Flow-Py's log path count, travel angle, energy line height, flux and
  path length;
- maximum travel angle within 150 and 450 m, and maximum path count within
  450 m.

**Compute:** both ports ran over all 175 areas in 69 minutes, on 3 build
workers with 2 Flow-Py threads each, while sharing the machine with other
runs. A median area takes about 30 s, the largest 5.5 min.

**Scoring:** a one-stage LightGBM on the cached kNNDM folds, with the same
pixels (aligned to the baseline's rows), settings and tuning as the canopy
and edge experiments. Only the features differ.

## Rerun

The code isn't merged, since the result was negative. It's on the branch
[`runout-features`](https://github.com/jacKlinc/ates-model/tree/runout-features)
(`ates_model/runout.py`, `build --extras`, `experiments/runner.py`). From a
checkout of that branch:

```bash
ATES_DATA=path/to/ates FLOWPY_WORKERS=2 uv run python -m ates_model build --extras runout --out data/dataset-runout.npz --workers 3
uv run python experiments/runner.py align data/dataset-runout.npz
uv run python experiments/runner.py score data/dataset-runout.npz out/runout   # about 10 min on 8 cores
```

## Results

Raw: [scores-runout.json](scores-runout.json), [scores-baseline.json](scores-baseline.json).

| Tuned macro F1 | All | 0–60 m | 60–150 m | over 150 m | Sea to Sky | East Columbias | Complex rated lower |
|---|---|---|---|---|---|---|---|
| baseline | 0.7954 | 0.590 | 0.775 | 0.851 | 0.760 | 0.731 | 22.4% |
| + PRA and Flow-Py | 0.7959 | 0.591 | 0.777 | 0.851 | 0.762 | 0.740 | 22.3% |

Untuned: 0.7931 for the baseline, 0.7936 with PRA and Flow-Py.

## What it means

1. **The stand-ins were already good enough for the model.** The open-slope
   release share, D8 alpha, path length and release-above features carry
   most of what the real PRA and Flow-Py add at 30 m. The gain is +0.0005,
   a tenth of the +0.005 bar.
2. **The direction is right, everywhere, but the effect is tiny.** Every
   band and region is level or slightly up, and "complex rated lower"
   improves by 0.1 point.
   - The largest move is the east Columbias, +0.009. It holds only 40,009
     pixels, and the canopy variants moved it by similar amounts in the
     other direction, so this is within the noise of a few areas.
3. **With the canopy and edge experiments, this closes the input side for
   now.** Three different kinds of information each moved F1 by 0.001 or
   less:
   - better forest data (CHMv2);
   - explicit edge geometry;
   - physically based release and runout.

   That fits ADR 0001: at 0.80, the model is limited by how consistently
   the labels are drawn, not by what it can see.

## Caveats

- **One-stage model only.** The two-stage model wasn't run, because the
  variant didn't clear the bar.
- **AutoATES's own parameters, untuned.** Sykes et al. (2024) show the
  parameters matter locally. Tuned PRA or Flow-Py settings might add a
  little, but they are unlikely to recover an order of magnitude.
- **No forest friction in Flow-Py,** following AutoATES. The port supports
  it, but turning it on would add a forest effect the model already gets
  from canopy features.
