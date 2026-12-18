"""Model each area's mapper as biased, then predict for a neutral mapper.

Tanno et al. (2019) and Zhang et al. (2020) learn a confusion matrix per
annotator next to the classifier, so the classifier learns the consensus.
Here each area is one annotator, and its bias is two numbers, measured on
interior pixels (over 150 m from an edge) against the baseline's
out-of-fold probabilities:

- bias_ge2: share labelled challenging or complex, minus predicted;
- bias_ge3: share labelled complex, minus predicted.

The GBM trains with both as features, so it can put mapper leniency there
rather than in terrain. Test pixels get 0 for both: a mapper who agrees with
the model on average.

Caveat: the baseline's out-of-fold probability for a training area came from
a model that may have trained on this run's test fold, so test labels reach
training features at one remove. Test pixels' own features never see labels.

    uv run python experiments/2026-12-18-mapper-bias/run.py out/mapper-bias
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

INTERIOR_M = 150.0


def area_bias(y, p, area, bd):
    """Per-pixel copies of each area's (bias_ge2, bias_ge3)."""
    ua, inv = np.unique(area, return_inverse=True)
    m = bd > INTERIOR_M
    n = np.maximum(np.bincount(inv[m], minlength=len(ua)), 1)
    b2 = np.bincount(inv[m], (y[m] >= 2) - (p[m, 1] + p[m, 2]), len(ua)) / n
    b3 = np.bincount(inv[m], (y[m] == 3) - p[m, 2], len(ua)) / n
    return b2[inv].astype(np.float32), b3[inv].astype(np.float32)


def main(out: Path):
    d = np.load("data/dataset.npz")
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    y, bd = d["y"], d["boundary_m"]
    base = np.load("out/canopy/baseline/oof-gbm.npz")["proba"]
    X["bias_ge2"], X["bias_ge3"] = area_bias(y, base, d["area"], bd)
    folds = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes())
    proba = np.zeros((len(y), 3), np.float32)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for k, train, test in folds.splits(d["xy"]):
        part = out / f"fold{k}.npy"
        if part.exists():
            proba[test] = np.load(part)
            continue
        m = GBM().fit({n: v[train] for n, v in X.items()}, y[train])
        Xt = {n: v[test] for n, v in X.items()}
        Xt["bias_ge2"] = Xt["bias_ge3"] = np.zeros(test.sum(), np.float32)
        proba[test] = m.predict_proba(Xt)
        np.save(part, proba[test])
        print(f"  fold {k}: {time.time() - t0:.0f} s", file=sys.stderr)
    np.savez_compressed(out / "oof-gbm.npz", proba=proba, fold=folds.fold)
    tp, _ = tuned(proba, folds.fold, y)
    res = {"interior_m": INTERIOR_M,
           "untuned": report(y, (proba.argmax(1) + 1).astype(np.uint8), d), "tuned": report(y, tp, d)}
    (out / "scores.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("untuned", "tuned")}, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
