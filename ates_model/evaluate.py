"""Scores for ATES classes 1-3: confusion matrix, per-class precision, recall and F1, macro F1."""
from __future__ import annotations

import numpy as np

CLASSES = (1, 2, 3)
NAMES = {1: "simple", 2: "challenging", 3: "complex"}


def confusion(truth: np.ndarray, pred: np.ndarray) -> np.ndarray:
    """3x3 counts, rows truth, columns prediction. Pixels labelled 0 in either are ignored."""
    ok = (truth > 0) & (pred > 0)
    m = np.zeros((3, 3), np.int64)
    np.add.at(m, (truth[ok].astype(int) - 1, pred[ok].astype(int) - 1), 1)
    return m


def scores(m: np.ndarray) -> dict:
    tp = np.diag(m).astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        precision = np.where(m.sum(0) > 0, tp / m.sum(0), 0.0)
        recall = np.where(m.sum(1) > 0, tp / m.sum(1), 0.0)
        f1 = np.where(2 * tp + (m.sum(0) - tp) + (m.sum(1) - tp) > 0,
                      2 * tp / (2 * tp + (m.sum(0) - tp) + (m.sum(1) - tp)), 0.0)
    present = m.sum(1) > 0
    return {
        "n": int(m.sum()),
        "accuracy": float(tp.sum() / m.sum()) if m.sum() else 0.0,
        "macro_f1": float(f1[present].mean()) if present.any() else 0.0,
        "per_class": {NAMES[c]: {"precision": float(precision[i]), "recall": float(recall[i]),
                                 "f1": float(f1[i]), "support": int(m.sum(1)[i])}
                      for i, c in enumerate(CLASSES)},
        "confusion": m.tolist(),
    }
