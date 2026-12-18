"""mapping.train with the area-bias features of run.py, for the expert-map
test. Out-of-fold stage-1 predictions use bias 0, as at inference.

    uv run python experiments/2026-12-18-mapper-bias/train_final.py out/mapper-bias-final
    PYTHONPATH=experiments/2026-12-18-mapper-bias uv run python -m ates_model.external out/mapper-bias-final/model.pkl
"""
import pickle
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from neutral import BIAS, NeutralGBM  # noqa: E402
from run import area_bias  # noqa: E402

from ates_model.folds import buffered_train  # noqa: E402
from ates_model.mapping import context, stage2_features  # noqa: E402


def main(out: Path):
    d = np.load("data/dataset.npz")
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    y, xy, area = d["y"], d["xy"], d["area"]
    base = np.load("out/canopy/baseline/oof-gbm.npz")["proba"]
    X["bias_ge2"], X["bias_ge3"] = area_bias(y, base, area, d["boundary_m"])
    folds = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes())
    p_oof = np.full((len(y), 3), np.nan, np.float32)
    ctx = {}
    for k, tr, test in folds.splits(xy):
        t = time.time()
        near = ~buffered_train(xy, test, folds.buffer_m)
        m = NeutralGBM().fit({n: v[tr] for n, v in X.items()}, y[tr])
        p = np.full((len(y), 3), np.nan, np.float32)
        p[near] = m.predict_proba({n: v[near] for n, v in X.items() if n not in BIAS})
        p_oof[test] = p[test]
        for n, v in context(p, near, xy, area).items():
            ctx.setdefault(n, np.full(len(y), np.nan, np.float32))[test] = v[test]
        print(f"  fold {k} in {time.time() - t:.0f} s", file=sys.stderr)
    rows = np.arange(len(y))
    stage2 = NeutralGBM().fit(stage2_features(X, p_oof, ctx, rows), y)
    stage1 = NeutralGBM().fit(X, y)
    out.mkdir(parents=True, exist_ok=True)
    (out / "model.pkl").write_bytes(pickle.dumps({"stage1": stage1, "stage2": stage2}))
    print(f"wrote {out / 'model.pkl'}", file=sys.stderr)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
