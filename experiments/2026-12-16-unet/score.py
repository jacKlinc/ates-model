"""Score the U-Net's out-of-fold probabilities against the one-stage GBM, on
the same pixels and folds, and an average of the two.

Uses whichever folds out/unet holds, and scores the GBM on the same folds,
so a partial run compares like with like. "Tuned" applies per-fold class
weights chosen on the other scored folds (calibrate.tuned); with one fold
there are no other folds, so only untuned scores are given.

    uv run python experiments/2026-12-16-unet/score.py out/unet out/canopy/baseline/oof-gbm.npz

Several U-Net runs (e.g. seeds) separated by commas are averaged; scores
are written to the first directory as scores-<n runs>.json.
"""
import json
import pickle
import sys
from pathlib import Path

import numpy as np

from ates_model.calibrate import tuned
from ates_model.dataset import REGION_CODES
from ates_model.evaluate import confusion, scores

BANDS = {"0-60 m": (0, 60), "60-150 m": (60, 150), "over 150 m": (150, np.inf)}


def f1(y, p):
    return round(scores(confusion(y, p))["macro_f1"], 4)


def report(y, p, bd, region):
    r = {"all": f1(y, p)}
    for name, (lo, hi) in BANDS.items():
        sel = (bd > lo) & (bd <= hi) if lo else bd <= hi
        r[name] = f1(y[sel], p[sel])
    for name, code in REGION_CODES.items():
        if (region == code).any():
            r[name] = f1(y[region == code], p[region == code])
    m = np.array(scores(confusion(y, p))["confusion"])
    r["complex_rated_lower"] = round(float(m[2, :2].sum() / m[2].sum()), 4)
    return r


def load_run(unet_dir: Path, n: int):
    proba = np.full((n, 3), np.nan, np.float32)
    done = []
    for p in sorted(unet_dir.glob("fold*.npz")):
        a = np.load(p)
        proba[a["rows"]] = a["proba"]
        done.append(int(p.stem[4:]))
    return proba, done


def main(unet_dirs: str, gbm_path: Path):
    d = np.load("data/dataset.npz")
    fold_all = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes()).fold
    dirs = [Path(x) for x in unet_dirs.split(",")]
    runs = [load_run(u, len(d["y"])) for u in dirs]
    done = sorted(set.intersection(*(set(r[1]) for r in runs)))
    proba = np.mean([r[0] for r in runs], axis=0)
    sel = np.isin(fold_all, done)
    assert not np.isnan(proba[sel]).any()
    gbm = np.load(gbm_path)["proba"]
    y, bd, region, fold = d["y"][sel], d["boundary_m"][sel], d["region"][sel], fold_all[sel]
    out = {"runs": [str(u) for u in dirs], "folds": done, "pixels": int(sel.sum())}
    for name, pr in (("gbm", gbm[sel]), ("unet", proba[sel]), ("mean", (gbm[sel] + proba[sel]) / 2)):
        out[name] = {"untuned": report(y, (pr.argmax(1) + 1).astype(np.uint8), bd, region)}
        if len(done) > 1:
            tp, _ = tuned(pr, fold, y)
            out[name]["tuned"] = report(y, tp, bd, region)
    name = "scores.json" if len(dirs) == 1 else f"scores-{len(dirs)}.json"
    (dirs[0] / name).write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
