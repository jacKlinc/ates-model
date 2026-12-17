"""Shared tools for feature experiments: score a training table on the
baseline's cached kNNDM folds, and put a rebuilt table in the baseline's row
order first.

dataset.build concatenates areas in the order they finish, so two builds of
the same pixels can differ in row order; the cached folds are per row of the
baseline. Every variant is scored with the same folds, pixels and LightGBM
settings, so scores differ only by features.

    uv run python experiments/runner.py align data/dataset-x.npz
    uv run python experiments/runner.py score data/dataset-x.npz out/x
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


def score(path: Path, out: Path):
    d = np.load(path)
    base = np.load(BASE)
    assert np.array_equal(d["xy"], base["xy"]) and np.array_equal(d["y"], base["y"]), "pixels differ from the baseline table"
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    y, xy = d["y"], d["xy"]
    folds = pickle.loads(FOLDS.read_bytes())
    proba = np.zeros((len(y), 3), np.float32)
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    for k, train, test in folds.splits(xy):
        part = out / f"fold{k}.npy"  # saved per fold, so a stopped run resumes
        if part.exists():
            proba[test] = np.load(part)
            print(f"  fold {k}: loaded from {part}", file=sys.stderr)
            continue
        m = GBM().fit({n: v[train] for n, v in X.items()}, y[train])
        proba[test] = m.predict_proba({n: v[test] for n, v in X.items()})
        np.save(part, proba[test])
        print(f"  fold {k}: {time.time() - t0:.0f} s", file=sys.stderr)
    np.savez_compressed(out / "oof-gbm.npz", proba=proba, fold=folds.fold)
    raw = (proba.argmax(1) + 1).astype(np.uint8)
    tp, w = tuned(proba, folds.fold, y)
    res = {"dataset": str(path), "features": len(X), "untuned": report(y, raw, d), "tuned": report(y, tp, d),
           "weights": {str(k): v for k, v in w.items()}, "seconds": round(time.time() - t0)}
    (out / "scores.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("features", "untuned", "tuned")}, indent=1))



def order(d):
    return np.lexsort((d["xy"][:, 1], d["xy"][:, 0], d["area"]))


def align(path: Path, base_path: Path = Path("data/dataset.npz")):
    base, d = np.load(base_path), np.load(path)
    ob, od = order(base), order(d)
    perm = np.empty(len(ob), np.int64)
    perm[ob] = od                      # row i of the baseline is row perm[i] of the variant
    out = {k: (d[k][perm] if k != "pred_xy" and len(d[k]) == len(perm) else d[k]) for k in d.files}
    for k in ("xy", "y", "area", "block", "boundary_m"):
        assert np.array_equal(out[k], base[k]), k
    np.savez_compressed(path, **out)
    print(f"{path}: aligned to {base_path}")



if __name__ == "__main__":
    cmd, path = sys.argv[1], Path(sys.argv[2])
    if cmd == "align":
        align(path)
    elif cmd == "score":
        score(path, Path(sys.argv[3]))
    else:
        sys.exit(f"unknown command {cmd!r}: align or score")
