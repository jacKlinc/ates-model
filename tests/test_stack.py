"""stack: the two-stage model's out-of-fold run."""
import pickle

import numpy as np

from ates_model import stack
from ates_model.folds import Folds


def test_stack_run_writes_out_of_fold_probabilities(built, pipeline_world, tmp_path):
    _, _, path = built
    d = np.load(path)
    folds = Folds(fold=(d["area"] - 1) % 3, k=3, buffer_m=0.0, clusters=3, w=0.0,
                  cv_nnd=np.zeros(1), pred_nnd=np.zeros(1))
    fp = tmp_path / "folds.pkl"
    fp.write_bytes(pickle.dumps(folds))
    stack.run(path, tmp_path / "run", fp)
    for name in ("oof-stage1", "oof-stack"):
        o = np.load(tmp_path / "run" / f"{name}.npz")
        assert o["proba"].shape == (len(d["y"]), 3)
        assert np.allclose(o["proba"].sum(1), 1, atol=1e-4)
        assert np.array_equal(o["fold"], folds.fold)
