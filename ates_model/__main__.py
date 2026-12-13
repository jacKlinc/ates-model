"""python -m ates_model build|evaluate. See the README."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

from . import dataset
from .evaluate import confusion, scores
from .folds import area_folds, buffered_train, knndm
from .models import MODELS

REGIONS = {v: k for k, v in dataset.REGION_CODES.items()}


def load(path: Path):
    d = np.load(path)
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    return d, X


def out_of_fold(model_cls, X, y, xy, folds):
    pred = np.zeros_like(y)
    for _, train, test in folds.splits(xy):
        m = model_cls().fit({k: v[train] for k, v in X.items()}, y[train])
        pred[test] = m.predict({k: v[test] for k, v in X.items()})
    return pred


def by_region(y, pred, region):
    out = {"all": scores(confusion(y, pred))}
    for code, name in REGIONS.items():
        sel = region == code
        if sel.any():
            out[name] = scores(confusion(y[sel], pred[sel]))
    return out


def cross_region(model_cls, X, y, xy, region, buffer_m):
    """Train without one region, test on it."""
    out = {}
    for name in ("sea-to-sky", "rockies", "east-columbias"):
        test = region == dataset.REGION_CODES[name]
        if not test.any():
            continue
        train = buffered_train(xy, test, buffer_m)
        m = model_cls().fit({k: v[train] for k, v in X.items()}, y[train])
        out[name] = scores(confusion(y[test], m.predict({k: v[test] for k, v in X.items()})))
    return out


def fmt(s):
    pc = s["per_class"]
    return (f"{s['macro_f1']:.3f} | {pc['simple']['recall']:.2f} | {pc['challenging']['recall']:.2f} | "
            f"{pc['complex']['recall']:.2f} | {s['n']:,}")


def evaluate(path: Path, out: Path, k: int, buffer_m: float) -> None:
    d, X = load(path)
    y, xy, region, area, block = d["y"], d["xy"], d["region"], d["area"], d["block"]
    print(f"{y.size:,} pixels, {np.unique(area).size} areas, {np.unique(block).size} blocks", file=sys.stderr)
    folds = {
        "kNNDM blocks": knndm(xy, block, d["pred_xy"], k=k, buffer_m=buffer_m),
        "whole areas": area_folds(area, xy, d["pred_xy"], k=k, buffer_m=buffer_m),
    }
    results = {"folds": {}, "models": {}}
    for name, f in folds.items():
        results["folds"][name] = {
            "groups": f.clusters, "w_m": f.w,
            "cv_nnd_median_m": float(np.median(f.cv_nnd)), "pred_nnd_median_m": float(np.median(f.pred_nnd)),
        }
    for key, cls in MODELS.items():
        r = {name: by_region(y, out_of_fold(cls, X, y, xy, f), region) for name, f in folds.items()}
        r["cross-region"] = cross_region(cls, X, y, xy, region, buffer_m)
        results["models"][cls.name] = r

    lines = [f"Buffer {buffer_m:.0f} m, {k} folds.", "",
             "| Folds | Groups | Test-to-train median | Map-to-labels median | Mismatch (W) |", "|---|---|---|---|---|"]
    for name, f in results["folds"].items():
        lines.append(f"| {name} | {f['groups']} | {f['cv_nnd_median_m']:.0f} m | {f['pred_nnd_median_m']:.0f} m | {f['w_m']:.0f} m |")
    lines += ["", "| Model | Test | Region | Macro F1 | Recall simple | Recall challenging | Recall complex | Pixels |",
              "|---|---|---|---|---|---|---|---|"]
    for model, r in results["models"].items():
        for test, regions in r.items():
            for reg, s in regions.items():
                lines.append(f"| {model} | {test} | {reg} | {fmt(s)} |")
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(results, indent=1))
    (out / "results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main(argv=None):
    p = argparse.ArgumentParser(prog="ates_model")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build the training table from the ATES KMZs")
    b.add_argument("--data", type=Path, default=os.environ.get("ATES_DATA"), help="folder with index.json and the KMZs (or ATES_DATA)")
    b.add_argument("--work", type=Path, default=Path("data/cache"))
    b.add_argument("--out", type=Path, default=Path("data/dataset.npz"))
    b.add_argument("--stride", type=int, default=2)
    b.add_argument("--workers", type=int, default=6)
    e = sub.add_parser("evaluate", help="score the models with spatial cross-validation")
    e.add_argument("--dataset", type=Path, default=Path("data/dataset.npz"))
    e.add_argument("--out", type=Path, default=Path("out"))
    e.add_argument("-k", type=int, default=5)
    e.add_argument("--buffer", type=float, default=1000.0, help="metres; at least the widest feature window")
    a = p.parse_args(argv)
    if a.cmd == "build":
        if not a.data:
            p.error("--data or ATES_DATA is required")
        dataset.build(a.data, a.work, a.out, a.stride, a.workers)
    else:
        evaluate(a.dataset, a.out, a.k, a.buffer)


if __name__ == "__main__":
    main()
