"""Per-class probability weights tuned for macro F1, without peeking.

The model is trained with classes weighted equally, which is not
necessarily what maximises macro F1. Each fold's weights are chosen on the
other folds' out-of-fold probabilities only, then applied to that fold.

    python -m ates_model.calibrate out/run7/oof-gbm.npz
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np

from .evaluate import confusion, scores

GRID = np.round(np.arange(0.3, 1.51, 0.05), 2)


def macro_f1(y, p):
    return scores(confusion(y, p))["macro_f1"]


def best_weights(proba, y, sample=400_000, seed=0):
    """(w_challenging, w_complex), simple fixed at 1, maximising macro F1."""
    if len(y) > sample:
        idx = np.random.default_rng(seed).choice(len(y), sample, replace=False)
        proba, y = proba[idx], y[idx]
    best, arg = -1.0, (1.0, 1.0)
    for w2, w3 in itertools.product(GRID, GRID):
        p = (proba * np.array([1.0, w2, w3])).argmax(1) + 1
        f = macro_f1(y, p)
        if f > best:
            best, arg = f, (float(w2), float(w3))
    return arg


def tuned(proba, fold, y):
    """Predictions with each fold's weights tuned on the other folds."""
    pred = np.zeros(len(y), np.uint8)
    weights = {}
    for f in np.unique(fold):
        other = fold != f
        w = best_weights(proba[other], y[other])
        weights[int(f)] = w
        pred[fold == f] = ((proba[fold == f] * np.array([1.0, *w])).argmax(1) + 1).astype(np.uint8)
    return pred, weights


def main(argv=None):
    from .dataset import REGION_CODES
    argv = argv or sys.argv[1:]
    oof = np.load(argv[0])
    d = np.load(argv[1] if len(argv) > 1 else "data/dataset.npz")
    y, region = d["y"], d["region"]
    base = (oof["proba"].argmax(1) + 1).astype(np.uint8)
    pred, weights = tuned(oof["proba"], oof["fold"], y)
    print("weights per fold (challenging, complex):", weights)
    print("| Region | Macro F1 before | Macro F1 tuned | Recall simple / challenging / complex (tuned) |")
    print("|---|---|---|---|")
    for name, sel in [("all", np.ones(len(y), bool))] + [(n, region == c) for n, c in REGION_CODES.items()]:
        if not sel.any():
            continue
        s = scores(confusion(y[sel], pred[sel]))
        pc = s["per_class"]
        print(f"| {name} | {macro_f1(y[sel], base[sel]):.3f} | {s['macro_f1']:.3f} | "
              f"{pc['simple']['recall']:.2f} / {pc['challenging']['recall']:.2f} / {pc['complex']['recall']:.2f} |")


if __name__ == "__main__":
    main()


def by_boundary(oof_path, data="data/dataset.npz"):
    """Macro F1 by distance from the nearest zone of another class."""
    oof, d = np.load(oof_path), np.load(data)
    y, bd = d["y"], d["boundary_m"]
    pred = (oof["proba"].argmax(1) + 1).astype(np.uint8)
    print("| Distance from a zone boundary | Share of pixels | Macro F1 |")
    print("|---|---|---|")
    for lo, hi in [(0, 60), (60, 150), (150, 300), (300, np.inf)]:
        sel = (bd > lo) & (bd <= hi) if lo else bd <= hi
        print(f"| {lo:.0f}-{hi:.0f} m | {sel.mean():.0%} | {macro_f1(y[sel], pred[sel]):.3f} |")
