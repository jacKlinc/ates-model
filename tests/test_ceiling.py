"""The label-ceiling test's moves and scoring, on synthetic labels."""
import numpy as np
import pytest

from ates_model import ceiling
from ates_model.labels import Area



def strips(n=60, w=20):
    """Three vertical class strips, w pixels wide."""
    y = np.zeros((n, 3 * w), np.uint8)
    for c in range(3):
        y[:, c * w:(c + 1) * w] = c + 1
    return y


def test_edge_distance_counts_metres_to_another_class():
    y = strips()
    bd = ceiling.edge_distance(y, 30.0)
    assert bd[0, 19] == 30 and bd[0, 20] == 30  # either side of the 1|2 edge
    assert bd[0, 0] == 20 * 30                     # far side of the simple strip
    assert np.isinf(ceiling.edge_distance(np.ones((5, 5), np.uint8), 30.0)).all()


@pytest.mark.parametrize("dr,dc", [(0, 3), (2, 0), (-1, -4)])
def test_shifted_moves_and_pads_with_zero(dr, dc):
    y = strips()
    s = ceiling.shifted(y, dr, dc)
    assert s.shape == y.shape
    r0, c0 = max(dr, 0), max(dc, 0)
    r1, c1 = y.shape[0] + min(dr, 0), y.shape[1] + min(dc, 0)
    assert np.array_equal(s[r0:r1, c0:c1], y[r0 - dr:r1 - dr, c0 - dc:c1 - dc])
    assert (s == 0).sum() == y.size - (r1 - r0) * (c1 - c0)


def test_wobbled_zero_is_identity_and_rms_grows_disagreement():
    y = strips(80, 30)
    rng = np.random.default_rng(0)
    assert np.array_equal(ceiling.wobbled(y, 0.0, 10.0, rng), y)
    dis = [((ceiling.wobbled(y, px, 10.0, np.random.default_rng(1)) != y) & (y > 0)).mean() for px in (0.5, 1, 3)]
    assert dis[0] < dis[1] < dis[2]


def square_area():
    ring = [(-123.0, 50.0), (-122.99, 50.0), (-122.99, 50.01), (-123.0, 50.01), (-123.0, 50.0)]
    east = [(-122.99, 50.0), (-122.98, 50.0), (-122.98, 50.01), (-122.99, 50.01), (-122.99, 50.0)]
    return Area(1, "Square", "sea-to-sky", zones=[(1, [ring]), (3, [east])])


def test_area_confusions_are_perfect_without_moves_and_split_by_band():
    out = ceiling.area_confusions(square_area(), shifts_m=[0], wobbles_m=[], corr_m=300, seeds=[0], stride=1)
    m = out[("shift", 0, "all")]
    assert m.trace() == m.sum() > 0
    bands = sum(out[("shift", 0, b)] for b in range(len(ceiling.BANDS)))
    assert np.array_equal(bands, m)


def test_area_confusions_lose_agreement_only_near_edges():
    out = ceiling.area_confusions(square_area(), shifts_m=[60], wobbles_m=[30], corr_m=300, seeds=[0, 1], stride=1)
    far = out[("shift", 60, 2)]
    near = out[("shift", 60, 0)]
    assert far.trace() == far.sum()      # over 150 m from an edge: untouched by a 60 m move
    assert near.trace() < near.sum()
    assert out[("wobble", 30, "all")].sum() > 0


def test_main_writes_a_table(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ceiling, "load_areas", lambda data: [square_area()])

    class Inline:
        def __init__(self, *a): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def submit(self, fn, *a):
            from concurrent.futures import Future
            f = Future()
            f.set_result(fn(*a))
            return f

    monkeypatch.setattr(ceiling, "ProcessPoolExecutor", Inline)
    out = tmp_path / "c.json"
    ceiling.main(["--data", str(tmp_path), "--shifts", "30", "--wobbles", "15", "--seeds", "1", "--out", str(out)])
    import json
    res = json.loads(out.read_text())
    assert [r["kind"] for r in res["rows"]] == ["shift", "wobble"]
    assert all(0 <= r["all"] <= 1 for r in res["rows"])
    assert "| shift | 30 m |" in capsys.readouterr().out


def test_main_needs_data(monkeypatch):
    monkeypatch.delenv("ATES_DATA", raising=False)
    with pytest.raises(SystemExit):
        ceiling.main([])
