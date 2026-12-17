import numpy as np
import pytest

from ates_model import ates_slope


def test_quantile_matches_numpy_on_a_uniform_window():
    rng = np.random.default_rng(0)
    slope = rng.uniform(0, 50, (61, 61)).astype(np.float32)
    f = ates_slope.compute(slope, np.zeros_like(slope), 30.0)
    # 210 m window = 7 x 7; check the centre against numpy on the same window.
    win = slope[27:34, 27:34]
    assert f["slope_p90_210"][30, 30] == pytest.approx(np.quantile(win, 0.90), abs=ates_slope.STEP)
    assert f["slope_le25_210"][30, 30] == pytest.approx((win <= 25).mean(), abs=1e-5)


def test_flat_open_ground_is_class_0_and_steep_open_ground_is_extreme():
    flat = np.full((40, 40), 5.0, np.float32)
    f = ates_slope.compute(flat, np.zeros_like(flat), 30.0)
    assert f["table6_open_450"][20, 20] == 0
    assert f["table6_450"][20, 20] == 0
    steep = np.full((40, 40), 42.0, np.float32)
    f = ates_slope.compute(steep, np.zeros_like(steep), 30.0)
    assert f["table6_open_450"][20, 20] == 4


def test_forest_raises_the_slope_a_class_tolerates():
    # 28 degrees everywhere: challenging when open (90% <= 30), simple-ish when dense.
    s = np.full((40, 40), 28.0, np.float32)
    open_ = ates_slope.compute(s, np.zeros_like(s), 30.0)
    dense = ates_slope.compute(s, np.ones_like(s), 30.0)
    assert open_["table6_450"][20, 20] == 2
    assert dense["table6_450"][20, 20] == 0
    assert np.isnan(open_["slope_p90_dense_450"][20, 20])  # no dense forest in the window
    assert dense["forest_dense_450"][20, 20] == pytest.approx(1.0)


def test_mixed_terrain_is_complex():
    s = np.full((40, 40), 15.0, np.float32)
    s[::2] = 38.0  # half the slopes at 38 degrees
    f = ates_slope.compute(s, np.zeros_like(s), 30.0)
    assert f["table6_open_450"][20, 20] == 4  # 50% of slopes over 35 degrees
    s[::2] = 15.0
    s[::4] = 33.0  # a quarter at 33 degrees
    f = ates_slope.compute(s, np.zeros_like(s), 30.0)
    assert f["table6_open_450"][20, 20] == 3


def test_all_features_are_float32_and_shaped_like_the_input():
    s = np.random.default_rng(1).uniform(0, 45, (30, 50)).astype(np.float32)
    f = ates_slope.compute(s, np.full_like(s, 0.5), 30.0)
    assert len(f) == 3 * (2 + len(ates_slope.SHARES) + 3 * 3 + 1)
    for k, v in f.items():
        assert v.shape == s.shape and v.dtype == np.float32, k


def test_soft_density_weights_sum_to_one_and_peak_where_expected():
    c = np.linspace(0, 1, 11)
    d = ates_slope.density(c, soft=True)
    assert np.allclose(d["open"] + d["gladed"] + d["dense"], 1)
    assert d["open"][0] == 1 and d["gladed"][5] == 1 and d["dense"][-1] == 1


def test_soft_mode_matches_hard_mode_at_the_class_centres_and_adds_cover_features():
    s = np.full((40, 40), 28.0, np.float32)
    for cover, cls in ((0.0, 2), (1.0, 0)):
        f = ates_slope.compute(s, np.full_like(s, cover), 30.0, soft=True)
        assert f["table6_450"][20, 20] == cls
        assert f["cover_mean_450"][20, 20] == pytest.approx(cover)
        steep = ates_slope.compute(s + 4, np.full_like(s, cover), 30.0, soft=True)  # 32 degrees
        assert steep["cover_steep_450"][20, 20] == pytest.approx(cover)
    flat = np.full((40, 40), 5.0, np.float32)
    assert np.isnan(ates_slope.compute(flat, np.zeros_like(flat), 30.0, soft=True)["cover_steep_450"][20, 20])
