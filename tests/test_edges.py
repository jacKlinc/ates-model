"""edges: distances to slope breaks, drainage and ridge lines, and the forest edge."""
import numpy as np
import pytest

from ates_model import edges


def test_signed_distance_sign_and_clip():
    inside = np.zeros((1, 100), bool)
    inside[0, 50:] = True
    d = edges.signed_distance(inside, 30.0)
    assert d[0, 50] == 30 and d[0, 49] == -30
    assert d[0, 99] == 50 * 30 if 50 * 30 <= edges.CLIP_M else d[0, 99] == edges.CLIP_M
    assert d[0, 0] == -edges.CLIP_M
    assert (edges.signed_distance(np.ones((3, 3), bool), 30.0) == edges.CLIP_M).all()
    assert (edges.signed_distance(np.zeros((3, 3), bool), 30.0) == -edges.CLIP_M).all()


def test_distance_to_empty_mask_is_clip():
    assert (edges.distance_to(np.zeros((4, 4), bool), 30.0) == edges.CLIP_M).all()


def ridge_and_valley(n=80, res=30.0):
    """A ridge along column 20 and a valley along column 60, slopes ~30 degrees, falling to the south."""
    c = np.arange(n)[None, :].repeat(n, 0)
    r = np.arange(n)[:, None].repeat(n, 1)
    tri = np.abs(((c - 20) % 80) - 40)  # 40 at the ridge, 0 at the valley
    return (1000 + tri * res * np.tan(np.radians(30)) - r * res * 0.05).astype(np.float32)


def test_ridges_channels_and_hillslope_position():
    z = ridge_and_valley()
    canopy = np.zeros_like(z)
    canopy[:, :40] = 20  # forest on the west half
    f = edges.compute(z, canopy, 30.0)
    mid = 40
    assert f["dist_ridge"][mid, 20] == 0 and f["dist_channel"][mid, 60] == 0
    assert f["hillslope_pos"][mid, 20] == pytest.approx(1) and f["hillslope_pos"][mid, 60] == 0
    assert 0.3 < f["hillslope_pos"][mid, 40] < 0.7
    assert f["forest_edge"][mid, 30] > 0 > f["forest_edge"][mid, 50]
    # On ~30 degree slopes: the 25-degree line is behind us, the 35-degree line ahead.
    assert f["slope_dist_25"][mid, 40] > 0 > f["slope_dist_35"][mid, 40]
    assert f["slope_break_max_150"][mid, 20] > f["slope_break"][mid, 40]
    assert all(v.dtype == np.float32 and v.shape == z.shape for v in f.values())


def test_cached(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(edges, "compute", lambda z, c, r: calls.append(1) or {"a": np.ones(2, np.float32)})
    out = tmp_path / "e" / "1.npz"
    edges.cached(None, None, 30.0, out)
    assert np.array_equal(edges.cached(None, None, 30.0, out)["a"], np.ones(2)) and len(calls) == 1
