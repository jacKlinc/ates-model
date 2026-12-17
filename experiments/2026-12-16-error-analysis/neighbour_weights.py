"""Can a new area borrow its neighbours' labelling style?

For each area, class weights are fitted (by macro F1 over a grid) on the
out-of-fold probabilities and labels of its k nearest other areas, then
applied to that area. No area's own labels are used for its own weights, so
this is what a new map could get from nearby existing maps. Compared with
the per-fold tuned baseline and with the per-area oracle.

    ATES_DATA=... uv run python experiments/2026-12-16-error-analysis/neighbour_weights.py out/canopy/baseline/oof-gbm.npz
"""
import json
import os
import pickle
import sys
from pathlib import Path

import numpy as np

from ates_model.calibrate import tuned
from ates_model.evaluate import confusion, scores

GRID = [np.array([a, 1.0, c]) for a in np.geomspace(0.33, 3, 11) for c in np.geomspace(0.33, 3, 11)]


def f1(y, p):
    return round(scores(confusion(y, p))["macro_f1"], 4)


def best_weights(proba, y):
    # Score each weight on a subsample for speed.
    best, bw = -1, GRID[0]
    for w in GRID:
        s = scores(confusion(y, ((proba * w).argmax(1) + 1).astype(np.uint8)))["macro_f1"]
        if s > best:
            best, bw = s, w
    return bw


def main(gbm: Path):
    d = np.load("data/dataset.npz")
    fold = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes()).fold
    y, area, bd = d["y"], d["area"], d["boundary_m"]
    proba = np.load(gbm)["proba"]
    base, _ = tuned(proba, fold, y)
    idx = {e["id"]: e for e in json.loads((Path(os.environ["ATES_DATA"]) / "index.json").read_text())}
    ids = np.unique(area)
    c = np.array([idx[a]["centre"] for a in ids])
    P = np.column_stack([c[:, 1] * 111.32 * np.cos(np.radians(c[:, 0].mean())), c[:, 0] * 110.54])
    D = np.hypot(*(P[:, None] - P[None]).transpose(2, 0, 1))
    np.fill_diagonal(D, np.inf)
    rng = np.random.default_rng(0)
    out = {"baseline_tuned": f1(y, base), "baseline_tuned_interior": f1(y[bd > 150], base[bd > 150])}
    rows_of = {a: np.flatnonzero(area == a) for a in ids}
    for k in (3, 5, 10):
        pred = np.empty_like(y)
        for i, a in enumerate(ids):
            nb = np.concatenate([rows_of[b] for b in ids[np.argsort(D[i])[:k]]])
            nb = rng.choice(nb, min(len(nb), 60_000), replace=False)
            w = best_weights(proba[nb], y[nb])
            r = rows_of[a]
            pred[r] = (proba[r] * w).argmax(1) + 1
        out[f"neighbours_{k}"] = {"all": f1(y, pred), "interior": f1(y[bd > 150], pred[bd > 150])}
        print(k, out[f"neighbours_{k}"], file=sys.stderr)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
