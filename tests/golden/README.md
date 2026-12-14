# Golden outputs for the Flow-Py and PRA ports

Made by `tests/oracle/make_goldens.py` from the **original, unmodified**
AutoATES v2.0 code in [ice-autoATES](https://github.com/jacKlinc/ice-autoATES)
(`autoates_v2/FlowPy_detrainment`, `autoates_v2/PRA/PRA_AutoATES-v2.0.py`):

    baselines/.venv/bin/python -I tests/oracle/make_goldens.py ~/repos/ice-autoATES

Takes about 10 minutes (the original Flow-Py is the slow part). Deterministic:
rerunning gives the same files.

- `flowpy/testdata/golden/<case>/` (Go convention: test data lives in the
  package that reads it): `meta.json` (grid, parameters), `dem.f32` (float32, NaN =
  no data), `release.u8`, optional `forest.f32` (0..1), and the outputs of
  `calculation_effect` as gzipped float64: `zdelta`, `flux`, `count`,
  `zdelta_sum`, `fp_angle`, `fp_distance`. Read by `flowpy/flowpy_test.go`.
- `tests/golden/pra/<case>.npz`: inputs, parameters, and the original's `windshelter`,
  `pra_continuous` and `pra_binary` rasters. Read by `tests/test_pra.py`.

Fixtures are synthetic terrain (planes, a parabolic channel, cone, bowl,
flat, dam, no-data hole, edge release, a symmetric valley for ties, seeded
rough terrain, slope bands, ridge, pit, islands) plus a crop of the Bow
Summit DEM, PRA and forest from AutoATES v2.0's test data.

Licences: Flow-Py and the AutoATES PRA are GPL-3.0, and so are these
outputs and the Bow Summit test data they include.
