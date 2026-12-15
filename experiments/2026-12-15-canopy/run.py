"""One-stage LightGBM, out of fold on the cached kNNDM folds, for one training table.

Every variant uses the same folds file and must have the same pixels, so the
scores differ only by features. Writes oof-gbm.npz and scores.json to out.

    uv run python experiments/2026-12-15-canopy/run.py data/dataset-chm-add.npz out/canopy/add
"""
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np

from ates_model.calibrate import tuned
from ates_model.dataset import REGION_CODES
from ates_model.evaluate import confusion, scores
from ates_model.models import GBM

FOLDS = Path("data/folds-knndm-5-1000.pkl")
BASE = Path("data/dataset.npz")
BANDS = {"0-60 m": (0, 60), "60-150 m": (60, 150), "over 150 m": (150, np.inf)}


def f1(y, p):
    return round(scores(confusion(y, p))["macro_f1"], 4)


def report(y, p, d):
    bd, region = d["boundary_m"], d["region"]
    r = {"all": f1(y, p)}
    for name, (lo, hi) in BANDS.items():
        sel = (bd > lo) & (bd <= hi) if lo else bd <= hi
        r[name] = f1(y[sel], p[sel])
    for name, code in REGION_CODES.items():
        if (region == code).any():
            r[name] = f1(y[region == code], p[region == code])
    s = scores(confusion(y, p))
    r["recall"] = {k: round(v["recall"], 4) for k, v in s["per_class"].items()}
    m = np.array(s["confusion"])
    r["complex_rated_lower"] = round(float(m[2, :2].sum() / m[2].sum()), 4)
    return r


def main(path: Path, out: Path):
    d = np.load(path)
    base = np.load(BASE)
    assert np.array_equal(d["xy"], base["xy"]) and np.array_equal(d["y"], base["y"]), "pixels differ from the baseline table"
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    y, xy = d["y"], d["xy"]
    folds = pickle.loads(FOLDS.read_bytes())
    proba = np.zeros((len(y), 3), np.float32)
    t0 = time.time()
    for k, train, test in folds.splits(xy):
        m = GBM().fit({n: v[train] for n, v in X.items()}, y[train])
        proba[test] = m.predict_proba({n: v[test] for n, v in X.items()})
        print(f"  fold {k}: {time.time() - t0:.0f} s", file=sys.stderr)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "oof-gbm.npz", proba=proba, fold=folds.fold)
    raw = (proba.argmax(1) + 1).astype(np.uint8)
    tp, w = tuned(proba, folds.fold, y)
    res = {"dataset": str(path), "features": len(X), "untuned": report(y, raw, d), "tuned": report(y, tp, d),
           "weights": {str(k): v for k, v in w.items()}, "seconds": round(time.time() - t0)}
    (out / "scores.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("features", "untuned", "tuned")}, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
