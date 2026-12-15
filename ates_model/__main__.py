"""python -m ates_model build|evaluate. See the README."""
from __future__ import annotations

import argparse
import json
import os
import pickle
import time
import sys
from pathlib import Path

import numpy as np

from . import dataset
from .evaluate import confusion, scores
from .folds import area_folds, buffered_train, knndm
from .models import MODELS

REGIONS = {v: k for k, v in dataset.REGION_CODES.items()}
FOLD_NAMES = {"knndm": "kNNDM blocks", "areas": "whole areas"}


def load(path: Path):
    d = np.load(path)
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    return d, X


def out_of_fold(model_cls, X, y, xy, folds, keep_models=None, proba=None):
    pred = np.zeros_like(y)
    for f, train, test in folds.splits(xy):
        t = time.time()
        m = model_cls().fit({k: v[train] for k, v in X.items()}, y[train])
        if proba is not None and hasattr(m, "predict_proba"):
            proba[test] = m.predict_proba({k: v[test] for k, v in X.items()})
            pred[test] = m.model.classes_[proba[test].argmax(1)]
        else:
            pred[test] = m.predict({k: v[test] for k, v in X.items()})
        if keep_models is not None:
            keep_models.append(m)
        print(f"    {model_cls.name}: fold {f} in {time.time() - t:.0f} s", file=sys.stderr)
    return pred


def autoates_predictions(folder: Path, area, xy, areas_meta):
    """AutoATES class at each pixel of the areas it was run on (0 elsewhere).

    Its classes 0 (non-avalanche) and 4 (extreme) are folded into 1 and 3, and
    its no-data into 1, so every pixel of those areas gets a prediction."""
    import rasterio
    from pyproj import Transformer
    from .grid import ALBERS
    pred = np.zeros(len(area), np.uint8)
    for tif in sorted(folder.glob("*.tif")):
        sel = area == int(tif.stem)
        if not sel.any():
            continue
        with rasterio.open(tif) as ds:
            a = ds.read(1)
            tx = Transformer.from_crs(ALBERS, ds.crs, always_xy=True)
            x, y = tx.transform(xy[sel, 0], xy[sel, 1])
            rows, cols = rasterio.transform.rowcol(ds.transform, x, y)
        v = a[np.asarray(rows), np.asarray(cols)]
        pred[sel] = np.where(v >= 4, 3, np.where(v <= 1, 1, v)).astype(np.uint8)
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


def evaluate(path: Path, out: Path, k: int, buffer_m: float, models=None, autoates=(), fold_kinds=("knndm", "areas"), cross=True, smooth_data=None) -> None:
    d, X = load(path)
    y, xy, region, area, block = d["y"], d["xy"], d["region"], d["area"], d["block"]
    print(f"{y.size:,} pixels, {np.unique(area).size} areas, {np.unique(block).size} blocks", file=sys.stderr)
    folds = {}
    for name in fold_kinds:
        cache = path.with_name(f"folds-{name}-{k}-{buffer_m:.0f}.pkl")
        if cache.exists() and cache.stat().st_mtime > path.stat().st_mtime:
            folds[FOLD_NAMES[name]] = pickle.loads(cache.read_bytes())
        else:
            t = time.time()
            f = (knndm(xy, block, d["pred_xy"], k=k, buffer_m=buffer_m) if name == "knndm"
                 else area_folds(area, xy, d["pred_xy"], k=k, buffer_m=buffer_m))
            cache.write_bytes(pickle.dumps(f))
            folds[FOLD_NAMES[name]] = f
            print(f"  {name} folds in {time.time() - t:.0f} s", file=sys.stderr)
    results = {"folds": {}, "models": {}}
    for name, f in folds.items():
        results["folds"][name] = {
            "groups": f.clusters, "w_m": f.w,
            "cv_nnd_median_m": float(np.median(f.cv_nnd)), "pred_nnd_median_m": float(np.median(f.pred_nnd)),
        }
    oof = {}
    for key, cls in MODELS.items():
        if models and key not in models:
            continue
        r, keep = {}, None
        for name, f in folds.items():
            fitted = []
            proba = np.zeros((len(y), 3), np.float32) if name == "kNNDM blocks" else None
            p = out_of_fold(cls, X, y, xy, f, fitted, proba)
            if proba is not None and proba.any():
                out.mkdir(parents=True, exist_ok=True)
                np.savez_compressed(out / f"oof-{key}.npz", proba=proba, fold=f.fold)
            r[name] = by_region(y, p, region)
            if smooth_data and hasattr(cls, "predict_proba") and name == "kNNDM blocks":
                from .smooth import smoothed_oof
                for w, ps in smoothed_oof(fitted, f.fold, area, xy, smooth_data, path.parent / "cache").items():
                    r[f"{name}, smoothed {w * 30} m"] = by_region(y, ps, region)
            keep = p if keep is None else keep  # kNNDM predictions, for the AutoATES comparison
        r["_oof"] = keep
        if cross:
            r["cross-region"] = cross_region(cls, X, y, xy, region, buffer_m)
        results["models"][cls.name] = r
        oof[cls.name] = r.pop("_oof")
    # AutoATES ran only on some areas: compare everything on those pixels.
    for folder in autoates:
        if not folder.exists():
            continue
        pa = autoates_predictions(folder, area, xy, None)
        sel = pa > 0
        if not sel.any():
            continue
        tag = f"{folder.name} areas"
        results["models"][f"AutoATES v2 ({'no forest' if 'noforest' in folder.name else 'with forest'})"] = {
            tag: by_region(y[sel], pa[sel], region[sel])}
        for name, p in oof.items():
            results["models"][name][tag] = by_region(y[sel], p[sel], region[sel])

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
    b.add_argument("--chm", choices=["none", "add", "replace"], default="none",
                   help="CHMv2 canopy features: add them, or replace the DSM - DTM canopy with them")
    e = sub.add_parser("evaluate", help="score the models with spatial cross-validation")
    e.add_argument("--dataset", type=Path, default=Path("data/dataset.npz"))
    e.add_argument("--out", type=Path, default=Path("out"))
    e.add_argument("-k", type=int, default=5)
    e.add_argument("--buffer", type=float, default=1000.0, help="metres; at least the widest feature window")
    e.add_argument("--folds", nargs="*", default=["knndm", "areas"], choices=list(FOLD_NAMES))
    e.add_argument("--no-cross", action="store_true", help="skip the cross-region test")
    e.add_argument("--smooth", type=Path, help="ATES KMZ folder: also score probability-smoothed predictions")
    e.add_argument("--models", nargs="*", help=f"some of {list(MODELS)} (default all)")
    e.add_argument("--autoates", nargs="*", type=Path, default=[Path("data/autoates"), Path("data/autoates-noforest")])
    a = p.parse_args(argv)
    if a.cmd == "build":
        if not a.data:
            p.error("--data or ATES_DATA is required")
        dataset.build(a.data, a.work, a.out, a.stride, a.workers, a.chm)
    else:
        evaluate(a.dataset, a.out, a.k, a.buffer, a.models, a.autoates, a.folds, not a.no_cross, a.smooth)


if __name__ == "__main__":
    main()
