"""smooth: out-of-fold predictions with probabilities smoothed over a window."""
import numpy as np

from ates_model import grid, smooth
from ates_model.models import GBM


def test_smoothed_oof_window_one_matches_the_model(built, pipeline_world):
    root, data, path = built
    d = np.load(path)
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    fold = (d["area"] - 1) % 3
    models = {f: GBM().fit({k: v[fold != f] for k, v in X.items()}, d["y"][fold != f]) for f in range(3)}
    out = smooth.smoothed_oof(models, fold, d["area"], d["xy"], data, root / "cache", windows=(1, 5), threads=1)
    assert set(out) == {1, 5}
    direct = np.zeros(len(fold), np.uint8)
    for f, m in models.items():
        direct[fold == f] = m.predict({k: v[fold == f] for k, v in X.items()})
    # Window 1 is the model's own prediction at each pixel (features rebuilt from the same fakes).
    assert (out[1] == direct).mean() > 0.99
    assert set(np.unique(out[5])) <= {1, 2, 3}


def test_rowcol_inverts_centres():
    g = grid.Grid(32610, 500_000.0, 5_550_000.0, 50, 40)
    r, c = np.array([0, 10, 49]), np.array([0, 20, 39])
    xy = g.albers(r, c)
    rr, cc = smooth.rowcol(g, xy)
    assert np.array_equal(rr, r) and np.array_equal(cc, c)
