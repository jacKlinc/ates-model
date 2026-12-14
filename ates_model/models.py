"""Models behind one interface: fit(X, y) then predict(X) -> classes 1-3.

X is a dict of feature name -> 1-D array, so models can pick their inputs.
"""
from __future__ import annotations

import numpy as np


class SlopeRule:
    """ice-autoATES's slope-only model: under 25 degrees simple, under 35
    challenging, otherwise complex (its class 4 from 45 degrees merged into 3).
    Needs no training."""
    name = "slope rule (25/35)"

    def fit(self, X, y):
        return self

    def predict(self, X):
        s = X["slope"]
        return np.where(s < 25, 1, np.where(s < 35, 2, 3)).astype(np.uint8)


class SlopeLookup:
    """The commonest class in the training data per 1-degree slope bin. The
    simplest learned model: it shows what slope alone can do when the
    thresholds are learned instead of fixed."""
    name = "slope lookup (learned)"

    def fit(self, X, y):
        b = np.clip(X["slope"].astype(int), 0, 89)
        counts = np.zeros((90, 4), np.int64)
        np.add.at(counts, (b, y.astype(int)), 1)
        counts[:, 0] = -1
        table = counts.argmax(1)
        # Bins never seen take the nearest seen bin.
        seen = counts[:, 1:].sum(1) > 0
        idx = np.flatnonzero(seen)
        near = idx[np.abs(np.arange(90)[:, None] - idx[None, :]).argmin(1)]
        self.table = table[near].astype(np.uint8)
        return self

    def predict(self, X):
        return self.table[np.clip(X["slope"].astype(int), 0, 89)]


class GBM:
    """LightGBM on every feature, classes weighted equally (we score macro F1).
    Trains on at most max_rows rows, sampled evenly."""
    name = "LightGBM, all features"
    max_rows = int(__import__("os").environ.get("GBM_ROWS", 600_000))
    params = dict(n_estimators=int(__import__("os").environ.get("GBM_TREES", 400)), learning_rate=0.05,
                  num_leaves=int(__import__("os").environ.get("GBM_LEAVES", 63)), min_child_samples=200,
                  subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0,
                  class_weight="balanced", n_jobs=int(__import__("os").environ.get("GBM_THREADS", 8)), verbose=-1)

    def __init__(self, features=None):
        self.features = features

    def _matrix(self, X):
        self.features = self.features or sorted(X)
        return np.column_stack([X[k] for k in self.features]).astype(np.float32)

    def fit(self, X, y):
        import lightgbm as lgb
        M = self._matrix(X)
        if len(y) > self.max_rows:
            idx = np.random.default_rng(0).choice(len(y), self.max_rows, replace=False)
            M, y = M[idx], y[idx]
        seeds = int(__import__("os").environ.get("GBM_SEEDS", 1))
        self.models = [lgb.LGBMClassifier(**self.params, random_state=s).fit(M, y) for s in range(seeds)]
        self.model = self.models[0]
        return self

    def predict_proba(self, X):
        """(n, 3) probabilities of classes 1, 2, 3, also when training lacked one."""
        M = self._matrix(X)
        out = np.zeros((len(M), 3))
        for m in self.models:
            out[:, m.classes_.astype(int) - 1] += m.predict_proba(M)
        return out / len(self.models)

    def predict(self, X):
        return (self.predict_proba(X).argmax(1) + 1).astype(np.uint8)


MODELS = {"slope-rule": SlopeRule, "slope-lookup": SlopeLookup, "gbm": GBM}
