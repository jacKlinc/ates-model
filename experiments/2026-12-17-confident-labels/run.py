"""Train the one-stage GBM mostly on pixels the mappers were confident about.

Markov et al. (2025) trained on isolated polygons drawn only where the expert
was sure, leaving class boundaries out. With continuous maps, distance from a
drawn edge is the nearest stand-in for confidence. Two variants, on the
baseline's folds, pixels and settings; scored on all test pixels as usual:

- weighted: sample weight rises linearly from FLOOR at the edge to 1 at RAMP_M;
- interior: training rows within MIN_M of an edge are dropped.

    uv run python experiments/2026-12-17-confident-labels/run.py weighted out/confident-weighted
    uv run python experiments/2026-12-17-confident-labels/run.py interior out/confident-interior
"""
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from runner import report  # noqa: E402

from ates_model.calibrate import tuned  # noqa: E402
from ates_model.models import GBM  # noqa: E402

FLOOR, RAMP_M, MIN_M = 0.1, 150.0, 60.0


class WeightedGBM(GBM):
    seed = 0  # row sample and LightGBM seed; train_final.py sets it for reseeded runs

    def fit(self, X, y, w):
        import lightgbm as lgb
        M = self._matrix(X)
        if len(y) > self.max_rows:
            idx = np.random.default_rng(self.seed).choice(len(y), self.max_rows, replace=False)
            M, y, w = M[idx], y[idx], w[idx]
        self.models = [lgb.LGBMClassifier(**self.params, random_state=self.seed).fit(M, y, sample_weight=w)]
        self.model = self.models[0]
        return self


def main(variant: str, out: Path):
    d = np.load("data/dataset.npz")
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    y, bd = d["y"], d["boundary_m"]
    folds = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes())
    weight = np.clip(FLOOR + (1 - FLOOR) * bd / RAMP_M, FLOOR, 1).astype(np.float32)
    proba = np.zeros((len(y), 3), np.float32)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for k, train, test in folds.splits(d["xy"]):
        part = out / f"fold{k}.npy"
        if part.exists():
            proba[test] = np.load(part)
            continue
        if variant == "weighted":
            m = WeightedGBM().fit({n: v[train] for n, v in X.items()}, y[train], weight[train])
        else:
            keep = train & (bd > MIN_M)
            m = GBM().fit({n: v[keep] for n, v in X.items()}, y[keep])
        proba[test] = m.predict_proba({n: v[test] for n, v in X.items()})
        np.save(part, proba[test])
        print(f"  fold {k}: {time.time() - t0:.0f} s", file=sys.stderr)
    np.savez_compressed(out / "oof-gbm.npz", proba=proba, fold=folds.fold)
    tp, w = tuned(proba, folds.fold, y)
    res = {"variant": variant, "floor": FLOOR, "ramp_m": RAMP_M, "min_m": MIN_M,
           "untuned": report(y, (proba.argmax(1) + 1).astype(np.uint8), d), "tuned": report(y, tp, d)}
    (out / "scores.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("untuned", "tuned")}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
