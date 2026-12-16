"""runout: AutoATES PRA and Flow-Py as features. Flow-Py is faked except in
one test that builds and runs the real Go port (skipped without Go)."""
import shutil

import numpy as np
import pytest

from ates_model import runout


def bowl(n=60, res=30.0):
    """A valley with 40-degree walls and a 300 m flat floor (columns 25-34)."""
    x = np.maximum(np.abs(np.arange(n) - n / 2 + 0.5) - 5, 0)[None, :].repeat(n, 0) * res
    return (1000 + np.tan(np.radians(40)) * x + 0.2 * np.arange(n)[:, None] * res).astype(np.float32)


def test_percent_canopy_cover():
    h = np.zeros((5, 5), np.float32)
    h[2, 2] = 10
    pcc = runout.percent_canopy_cover(h)
    assert pcc[2, 2] == pytest.approx(100 / 9) and pcc[0, 0] == 0


def test_compute_combines_pra_and_flowpy(monkeypatch):
    z = bowl()
    seen = {}

    def fake(zz, release, res, workers):
        seen["release"] = release
        reached = np.zeros(zz.shape, np.float32)
        reached[:, 25:35] = 3  # the valley floor
        return {"zdelta": reached * 10, "flux": reached / 3, "count": reached,
                "fp_angle": np.where(reached > 0, 30, 0).astype(np.float32), "fp_distance": reached * 100}

    monkeypatch.setattr(runout, "run_flowpy", fake)
    f = runout.compute(z, np.zeros_like(z), 30.0)
    assert {"pra", "pra_cont", "windshelter", "pra_frac_450", "fp_count", "fp_angle", "fp_angle_max_450",
            "fp_count_max_450", "fp_zdelta", "fp_flux", "fp_distance"} <= set(f)
    assert all(v.dtype == np.float32 and v.shape == z.shape for v in f.values())
    assert np.array_equal(seen["release"], f["pra"] == 1)
    assert f["pra"][10:50, 5:20].mean() > 0.5      # steep walls release
    assert f["pra"][10:50, 27:33].mean() == 0      # the flat floor doesn't
    assert f["fp_count"][:, 30].min() == pytest.approx(np.log1p(3))
    assert f["fp_angle_max_150"][:, 23].max() == 30  # windowed max reaches past the floor


def test_compute_without_release_skips_flowpy(monkeypatch):
    monkeypatch.setattr(runout, "run_flowpy", lambda *a: pytest.fail("Flow-Py run with no release"))
    z = np.full((30, 30), 1000, np.float32)
    f = runout.compute(z, np.zeros_like(z), 30.0)
    assert f["pra"].sum() == 0 and f["fp_count"].sum() == 0


def test_cached_computes_once(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(runout, "compute", lambda z, c, r, w: calls.append(1) or {"a": np.ones((2, 2), np.float32)})
    out = tmp_path / "x" / "1.npz"
    a = runout.cached(np.zeros((2, 2)), np.zeros((2, 2)), 30.0, out)
    b = runout.cached(np.zeros((2, 2)), np.zeros((2, 2)), 30.0, out)
    assert len(calls) == 1 and np.array_equal(a["a"], b["a"]) and not out.with_suffix(".part.npz").exists()


@pytest.mark.skipif(shutil.which("go") is None, reason="needs Go to build the Flow-Py port")
def test_run_flowpy_reaches_below_release():
    z = bowl()
    release = np.zeros(z.shape, bool)
    release[50:55, 10:15] = True   # a patch high on the west wall
    fp = runout.run_flowpy(z, release, 30.0, workers=2)
    assert set(fp) == set(runout.FLOWPY_OUT)
    assert fp["count"][release].min() >= 1
    assert fp["count"][50:55, 16:30].max() >= 1    # flows downhill towards the floor
    assert fp["count"][:, 45:].max() == 0          # never climbs the east wall
