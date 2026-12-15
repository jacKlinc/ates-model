"""The model's side of the label-ceiling comparison: macro F1 by distance from
a zone edge, for stage 1 and the two-stage model, plus what F1 would be if the
model were perfect near the edges or in the interior.

    uv run python experiments/2026-12-15-label-ceiling/model_bands.py out/run11 data/dataset.npz
"""
import json
import sys
from pathlib import Path

import numpy as np

from ates_model.evaluate import confusion, scores

BANDS = {"0-60 m": (0, 60), "60-150 m": (60, 150), "over 150 m": (150, np.inf)}


def f1(y, p):
    return round(scores(confusion(y, p))["macro_f1"], 4)


def main(run: Path, data: Path) -> dict:
    d = np.load(data)
    y, bd = d["y"], d["boundary_m"]
    out = {"run": str(run), "pixels": int(y.size), "bands": {}, "share": {}, "counterfactual": {}}
    for name, (lo, hi) in BANDS.items():
        out["share"][name] = round(float(((bd > lo) & (bd <= hi) if lo else bd <= hi).mean()), 4)
    for stage in ("oof-stage1", "oof-stack"):
        p = (np.load(run / f"{stage}.npz")["proba"].argmax(1) + 1).astype(np.uint8)
        row = {"all": f1(y, p)}
        for name, (lo, hi) in BANDS.items():
            sel = (bd > lo) & (bd <= hi) if lo else bd <= hi
            row[name] = f1(y[sel], p[sel])
        out["bands"][stage] = row
        if stage == "oof-stack":
            near = bd <= 150
            for name, fix in (("perfect within 150 m", near), ("perfect beyond 150 m", ~near)):
                q = p.copy()
                q[fix] = y[fix]
                out["counterfactual"][name] = f1(y, q)
    return out


if __name__ == "__main__":
    res = main(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(res, indent=1))
