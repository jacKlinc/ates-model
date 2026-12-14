"""Two-stage model: the second stage sees what the first predicted nearby.

Stage 1 is the usual LightGBM. Stage 2 gets the same features plus stage 1's
class probabilities for the pixel and averaged over windows around it, so it
can learn "this pixel looks simple, but everything around it is complex".

No peeking: every stage-1 probability that stage 2 sees comes from a model
that did not train on that pixel or anything within the buffer of it.
  - Test fold k: context from the stage-1 model trained on fold k's
    training set (test pixels and their buffer are unseen by it; windows
    reach at most ~850 m, inside the 1 km buffer).
  - Stage-2 training pixels: an inner CV over the other folds, each inner
    model trained on fold k's training set minus fold j and its buffer.
So 5 outer + 20 inner stage-1 fits, then 5 stage-2 fits.

    python -m ates_model.stack out/run11 [data/dataset.npz]
"""
from __future__ import annotations

import pickle
import sys
import time
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter

from .folds import buffered_train
from .models import GBM

CELL_M = 60.0          # pixels are sampled every 2nd 30 m pixel
WINDOWS = (5, 11, 21)  # cells: ~300 m, 660 m, 1.26 km across


def context(proba: np.ndarray, have: np.ndarray, xy: np.ndarray, area: np.ndarray) -> dict:
    """Window means of stage-1 probabilities, over pixels where `have` is set.

    Pixels are binned onto a 60 m raster per area (Albers is close enough to
    the sampling grid); windows average over the cells that have a prediction.
    """
    out = {f"ctx_p{c}_{w}": np.full(len(xy), np.nan, np.float32) for w in WINDOWS for c in (1, 2, 3)}
    for a in np.unique(area[have]):
        idx = np.nonzero((area == a) & have)[0]
        ij = np.floor((xy[idx] - xy[idx].min(0)) / CELL_M).astype(int)
        shape = tuple(ij.max(0) + 1)
        n = np.zeros(shape, np.float32)
        np.add.at(n, (ij[:, 0], ij[:, 1]), 1)
        sums = []
        for c in range(3):
            s = np.zeros(shape, np.float32)
            np.add.at(s, (ij[:, 0], ij[:, 1]), proba[idx, c])
            sums.append(s)
        for w in WINDOWS:
            nw = uniform_filter(n, w, mode="constant")
            for c in range(3):
                m = uniform_filter(sums[c], w, mode="constant") / np.maximum(nw, 1e-6)
                out[f"ctx_p{c + 1}_{w}"][idx] = m[ij[:, 0], ij[:, 1]]
    return out


def stage2_features(X, proba, ctx, rows):
    f = {k: v[rows] for k, v in X.items()}
    for c in range(3):
        f[f"p{c + 1}"] = proba[rows, c]
    f.update({k: v[rows] for k, v in ctx.items()})
    return f


def stage1(X, y, train, predict_on):
    m = GBM().fit({k: v[train] for k, v in X.items()}, y[train])
    proba = np.full((len(y), 3), np.nan, np.float32)
    proba[predict_on] = m.predict_proba({k: v[predict_on] for k, v in X.items()})
    return proba


def run(path: Path, out: Path, folds_path: Path):
    d = np.load(path)
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    y, xy, area = d["y"], d["xy"], d["area"]
    folds = pickle.loads(folds_path.read_bytes())
    fold, buf = folds.fold, folds.buffer_m
    proba2 = np.zeros((len(y), 3), np.float32)
    proba1 = np.zeros((len(y), 3), np.float32)
    for k, train, test in folds.splits(xy):
        t = time.time()
        # Stage-1 probabilities for the test fold and its surroundings.
        near_test = ~buffered_train(xy, test, buf)
        p_outer = stage1(X, y, train, near_test)
        proba1[test] = p_outer[test]
        ctx_test = context(p_outer, near_test, xy, area)
        # Inner CV: out-of-fold stage-1 probabilities for the training pixels.
        p_inner = np.full((len(y), 3), np.nan, np.float32)
        ctx_inner = {}
        for j in np.unique(fold[train]):
            tj = train & (fold == j)
            near_j = ~buffered_train(xy, tj, buf)
            inner_train = train & buffered_train(xy, tj, buf)
            pj = stage1(X, y, inner_train, near_j)
            p_inner[tj] = pj[tj]
            cj = context(pj, near_j, xy, area)
            for key, v in cj.items():
                ctx_inner.setdefault(key, np.full(len(y), np.nan, np.float32))[tj] = v[tj]
            print(f"  fold {k}: inner {j} done, {time.time() - t:.0f} s", file=sys.stderr)
        rows = np.nonzero(train)[0]
        m2 = GBM().fit(stage2_features(X, p_inner, ctx_inner, rows), y[rows])
        te = np.nonzero(test)[0]
        proba2[te] = m2.predict_proba(stage2_features(X, p_outer, ctx_test, te))
        print(f"fold {k} done in {time.time() - t:.0f} s", file=sys.stderr)
        out.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(out / "oof-stack.npz", proba=proba2, fold=fold, done=k)
    np.savez_compressed(out / "oof-stage1.npz", proba=proba1, fold=fold)
    np.savez_compressed(out / "oof-stack.npz", proba=proba2, fold=fold)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("data/dataset.npz")
    run(path, out, path.with_name("folds-knndm-5-1000.pkl"))
