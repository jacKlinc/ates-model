"""mapping.train, with every GBM fit weighted by distance from a drawn edge
(variant "weighted" of run.py), for the expert-map test (ates_model.external).

    uv run python experiments/2026-12-17-confident-labels/train_final.py out/confident-final
    uv run python -m ates_model.external out/confident-final/model.pkl

--seed N reseeds the row sample and LightGBM; --unweighted gives every row
weight 1, the plain baseline with the same seed, for a paired comparison.
"""
import argparse
import pickle
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from run import FLOOR, RAMP_M, WeightedGBM  # noqa: E402

from ates_model.folds import buffered_train  # noqa: E402
from ates_model.mapping import context, stage2_features  # noqa: E402


def main(out: Path, seed: int, unweighted: bool):
    WeightedGBM.seed = seed
    d = np.load("data/dataset.npz")
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    y, xy, area, bd = d["y"], d["xy"], d["area"], d["boundary_m"]
    w = np.clip(FLOOR + (1 - FLOOR) * bd / RAMP_M, FLOOR, 1).astype(np.float32)
    if unweighted:
        w = np.ones_like(w)
    folds = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes())
    p_oof = np.full((len(y), 3), np.nan, np.float32)
    ctx = {}
    for k, tr, test in folds.splits(xy):
        t = time.time()
        near = ~buffered_train(xy, test, folds.buffer_m)
        m = WeightedGBM().fit({n: v[tr] for n, v in X.items()}, y[tr], w[tr])
        p = np.full((len(y), 3), np.nan, np.float32)
        p[near] = m.predict_proba({n: v[near] for n, v in X.items()})
        p_oof[test] = p[test]
        for n, v in context(p, near, xy, area).items():
            ctx.setdefault(n, np.full(len(y), np.nan, np.float32))[test] = v[test]
        print(f"  fold {k} in {time.time() - t:.0f} s", file=sys.stderr)
    rows = np.arange(len(y))
    stage2 = WeightedGBM().fit(stage2_features(X, p_oof, ctx, rows), y, w)
    stage1 = WeightedGBM().fit(X, y, w)
    # Pickle as the plain GBM, so ates_model.external can load it; only fit differs.
    from ates_model.models import GBM
    stage1.__class__ = stage2.__class__ = GBM
    out.mkdir(parents=True, exist_ok=True)
    (out / "model.pkl").write_bytes(pickle.dumps({"stage1": stage1, "stage2": stage2}))
    print(f"wrote {out / 'model.pkl'}", file=sys.stderr)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--unweighted", action="store_true")
    a = ap.parse_args()
    main(a.out, a.seed, a.unweighted)
