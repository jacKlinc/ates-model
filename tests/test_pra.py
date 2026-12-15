"""Tests for the numpy port of AutoATES v2.0's PRA (potential release areas).

Golden tests compare against the ORIGINAL PRA_AutoATES-v2.0.py on the same
input (tests/golden/pra, made by tests/oracle/make_goldens.py). Property
tests check what must hold regardless.

The port must match the original, quirks included, for now: the
"forest membership <= 1e-5 becomes 1" rule, -9999 padding at the edges, and
a continuous value exactly at the threshold staying as it is. Bugs get fixed
after the port, against these tests, not during it.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from scipy.ndimage import label

from ates_model import pra  # the port; these tests fail until it exists

GOLDEN = Path(__file__).parent / "golden" / "pra"
CASES = sorted(GOLDEN.glob("*.npz"))
NODATA = -9999


def load(path):
    g = np.load(path)
    p = json.loads(str(g["params"]))
    forest = g["forest"] if g["forest"].size else None
    return g, p, forest


def run(dem, cell, p, forest=None):
    return pra.pra(dem, float(cell), forest=forest, forest_type=p["forest_type"], radius=p["radius"], prob=p["prob"],
                   winddir=p["winddir"], windtol=p["windtol"], pra_thd=p["pra_thd"], sf=p["sf"])


def default(**kw):
    return {"forest_type": "no_forest", "radius": 2, "prob": 0.5, "winddir": 0, "windtol": 180,
            "pra_thd": 0.15, "sf": 3, **kw}


def test_goldens_exist():
    assert len(CASES) >= 10, "run tests/oracle/make_goldens.py"


@pytest.mark.parametrize("path", CASES, ids=[c.stem for c in CASES])
def test_golden(path):
    g, p, forest = load(path)
    out = run(g["dem"], g["cell"], p, forest)
    assert out["windshelter"].shape == g["windshelter"].shape
    np.testing.assert_allclose(out["windshelter"], g["windshelter"], rtol=0, atol=1e-5)
    np.testing.assert_array_equal(out["pra_continuous"], g["pra_continuous"])
    np.testing.assert_array_equal(out["pra_binary"], g["pra_binary"])


@pytest.mark.parametrize("path", CASES, ids=[c.stem for c in CASES])
def test_output_types_and_ranges(path):
    g, p, forest = load(path)
    out = run(g["dem"], g["cell"], p, forest)
    assert out["pra_continuous"].dtype == np.int16 and out["pra_binary"].dtype == np.int16
    assert out["windshelter"].dtype == np.float32
    c = out["pra_continuous"]
    assert ((c >= 0) & (c <= 100)).all()
    # 0 and 1, plus the original's quirk: a cell exactly at the threshold
    # keeps its value (thd_equal).
    assert set(np.unique(out["pra_binary"])) <= {0, 1, int(p["pra_thd"] * 100)}
    ws = out["windshelter"][out["windshelter"] != NODATA]
    assert (np.abs(ws) <= np.pi / 2).all()


def test_inputs_unchanged():
    g, p, forest = load(GOLDEN / "nodata.npz")
    dem = g["dem"].copy()
    run(dem, g["cell"], p, forest)
    np.testing.assert_array_equal(dem, g["dem"])


# ---------- membership functions ----------

def test_cauchy_peaks_at_c_and_is_symmetric():
    x = np.linspace(0, 90, 181)
    y = pra.cauchy(x, a=11, b=4, c=43)
    assert y.max() == pytest.approx(1.0) and x[y.argmax()] == pytest.approx(43)
    np.testing.assert_allclose(pra.cauchy(43 + x, 11, 4, 43), pra.cauchy(43 - x, 11, 4, 43))
    assert ((y > 0) & (y <= 1)).all()


def test_slope_membership_matches_avalanche_terrain():
    """Release-prone slopes (35-50 deg) score high, gentle and cliffy ones low."""
    m = lambda d: float(pra.cauchy(np.array([d]), 11, 4, 43)[0])
    assert m(43) > m(38) > m(30) > m(20)
    assert m(43) > m(50) > m(60)
    assert m(38) > 0.8 and m(25) < 0.1 and m(65) < 0.1


def test_dense_forest_quirk_is_kept():
    """The original sets forest membership <= 1e-5 back to 1 (no forest
    effect): the port keeps it until we decide to fix it."""
    stems = pra.forest_membership(np.array([0.0, 500.0, 50000.0]), "stems")
    assert stems[0] > stems[1]
    assert stems[2] == 1.0


# ---------- wind shelter ----------

def test_ridge_is_exposed_and_pit_sheltered():
    g, p, _ = load(GOLDEN / "ridge.npz")
    ws = pra.windshelter(g["dem"], float(g["cell"]), p["radius"], p["prob"], p["winddir"], p["windtol"])
    crest = ws[10:30, 20]
    assert (crest < 0).all()
    g, p, _ = load(GOLDEN / "pit.npz")
    ws = pra.windshelter(g["dem"], float(g["cell"]), p["radius"], p["prob"], p["winddir"], p["windtol"])
    assert ws[20, 20] > 0.3


def test_windshelter_edges_are_nodata():
    g, p, _ = load(GOLDEN / "rough.npz")
    r = p["radius"]
    ws = pra.windshelter(g["dem"], float(g["cell"]), r, p["prob"], p["winddir"], p["windtol"])
    for edge in (ws[:r], ws[-r:], ws[:, :r], ws[:, -r:]):
        assert (edge == NODATA).all()
    assert (ws[r:-r, r:-r] != NODATA).all()


# ---------- whole PRA ----------

def integer_dem():
    g, _, _ = load(GOLDEN / "rough.npz")
    return np.round(g["dem"]), float(g["cell"])


def test_shift_invariance():
    """Only height differences matter. Integer heights keep the arithmetic exact."""
    dem, cell = integer_dem()
    a, b = run(dem, cell, default()), run(dem + 1024, cell, default())
    for k in a:
        np.testing.assert_array_equal(a[k], b[k], err_msg=k)


@pytest.mark.parametrize("k", [1, 2, 3])
def test_rotation_equivariance_without_wind_direction(k):
    """With wind from every direction (windtol 180), turning the terrain turns the result."""
    dem, cell = integer_dem()
    a = run(dem, cell, default())
    b = run(np.rot90(dem, k).copy(), cell, default())
    for key in a:
        np.testing.assert_array_equal(np.rot90(a[key], k), b[key], err_msg=key)


def test_more_forest_never_raises_release_probability():
    g, p, forest = load(GOLDEN / "rough_pcc.npz")
    lo = run(g["dem"], g["cell"], p, np.clip(forest, 0, 90))
    hi = run(g["dem"], g["cell"], p, np.clip(forest, 0, 90) + 10)
    assert (hi["pra_continuous"] <= lo["pra_continuous"]).all()


def test_no_forest_equals_zero_cover():
    """no_forest is pcc with zero cover."""
    dem, cell = integer_dem()
    a = run(dem, cell, default())
    b = run(dem, cell, default(forest_type="pcc"), np.zeros_like(dem))
    for k in a:
        np.testing.assert_array_equal(a[k], b[k], err_msg=k)


@pytest.mark.parametrize("sf", [0, 3, 10])
def test_sieve_leaves_no_small_release_islands(sf):
    dem, cell = integer_dem()
    b = run(dem, cell, default(sf=sf))["pra_binary"]
    lab, n = label(b == 1, structure=np.ones((3, 3)))
    sizes = np.bincount(lab.ravel())[1:]
    assert n > 0 and (sizes >= sf + 1).all()


@pytest.mark.parametrize("path", CASES, ids=[c.stem for c in CASES])
def test_original_satisfies_sieve_property(path):
    """Checks the property test above against the original, so it tests the right thing."""
    g, p, _ = load(path)
    lab, n = label(g["pra_binary"] == 1, structure=np.ones((3, 3)))
    if n:
        assert (np.bincount(lab.ravel())[1:] >= p["sf"] + 1).all()


def test_higher_threshold_never_adds_release():
    dem, cell = integer_dem()
    lo = run(dem, cell, default(sf=0))["pra_binary"]
    hi = run(dem, cell, default(sf=0, pra_thd=0.3))["pra_binary"]
    assert (hi <= lo).all()


def test_pra_rejects_what_the_original_cannot_run():
    z = np.full((12, 12), 1000.0)
    for ft in ("bav", "sen2cc", "nonsense"):
        with pytest.raises(ValueError, match="pcc, stems and no_forest"):
            pra.pra(z, 10.0, np.zeros_like(z), forest_type=ft)
    for ft in ("pcc", "stems"):
        with pytest.raises(ValueError, match="needs a forest layer"):
            pra.pra(z, 10.0, None, forest_type=ft)


def test_dem_smaller_than_the_wind_window():
    z = np.arange(16, dtype=float).reshape(4, 4) * 30 + 1000  # 4x4, window is 5x5
    ws = pra.windshelter(z, 10.0, radius=2)
    assert ws.shape == (4, 4) and (ws == pra.NODATA).all()
    out = pra.pra(z, 10.0)
    assert out["pra_binary"].shape == (4, 4) and not (out["pra_binary"] == 1).any()


def test_defaults_are_autoates():
    z = rough_dem()
    f = np.random.default_rng(3).uniform(0, 100, z.shape)
    a = pra.pra(z, 20.0)
    b = pra.pra(z, 20.0, None, forest_type="no_forest", radius=2, prob=0.5, winddir=0, windtol=180, pra_thd=0.15, sf=3)
    for k in a:
        np.testing.assert_array_equal(a[k], b[k], err_msg=k)
    np.testing.assert_array_equal(pra.windshelter(z, 20.0), pra.windshelter(z, 20.0, 2, 0.5, 0, 180))
    # The defaults matter: changing any of them changes this DEM's result.
    for kw in ({"radius": 3}, {"winddir": 90, "windtol": 45}, {"pra_thd": 0.3}, {"sf": 10}):
        c = pra.pra(z, 20.0, **kw)
        assert any((c[k] != a[k]).any() for k in a), kw


def rough_dem(n=40, seed=7):
    from scipy.ndimage import gaussian_filter
    return 1500 + gaussian_filter(np.random.default_rng(seed).normal(size=(n, n)), 3) * 900


def test_dem_is_read_as_float32():
    """The original reads a float32 GeoTIFF: heights between float32 values
    give what their float32 rounding gives."""
    z = rough_dem() + 1e-5 * np.random.default_rng(1).random((40, 40))  # not float32-exact
    a, b = pra.pra(z, 20.0), pra.pra(z.astype(np.float32).astype(float), 20.0)
    for k in a:
        np.testing.assert_array_equal(a[k], b[k], err_msg=k)


def test_forest_is_read_as_int16():
    z = rough_dem()
    pcc = np.random.default_rng(2).uniform(0, 100, z.shape)
    for ft, f in (("pcc", pcc), ("stems", pcc * 20)):
        a = pra.pra(z, 20.0, f, forest_type=ft)
        b = pra.pra(z, 20.0, f.astype(np.int16), forest_type=ft)
        for k in a:
            np.testing.assert_array_equal(a[k], b[k], err_msg=(ft, k))


def test_no_numpy_warnings(recwarn):
    z = rough_dem()
    z[5:12, 5:12] = np.nan                               # no data, wider than a window
    z[20:23, 20:23] = -500                               # below -100 m
    # (no-data wind shelter, -9999, overflows float32 in the Cauchy powers)
    pra.pra(z, 20.0, np.full(z.shape, 100), forest_type="pcc")
    assert not [w for w in recwarn if issubclass(w.category, RuntimeWarning)], [str(w.message) for w in recwarn]


@pytest.mark.parametrize("shape", [(3, 12), (12, 3), (4, 4), (4, 12), (12, 4)])
def test_dem_narrower_than_the_window_in_either_direction(shape):
    z = rough_dem()[: shape[0], : shape[1]]
    ws = pra.windshelter(z, 20.0, radius=2)
    assert ws.shape == shape and (ws == pra.NODATA).all()


def test_one_window_wide_gives_one_column():
    ws = pra.windshelter(rough_dem()[:12, :5], 20.0, radius=2)
    assert (ws[2:-2, 2] != pra.NODATA).all()
    assert (np.delete(ws, 2, axis=1) == pra.NODATA).all()


def test_one_window_high_gives_one_row():
    z = rough_dem()[:5, :12]
    ws = pra.windshelter(z, 20.0, radius=2)
    assert (ws[2, 2:-2] != pra.NODATA).all()
    assert (np.delete(ws, 2, axis=0) == pra.NODATA).all() and (ws[2, :2] == pra.NODATA).all()
