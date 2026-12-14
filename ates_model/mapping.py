"""Map the two-stage model over whole regions, as XYZ tiles for the web map.

    python -m ates_model.mapping train out/final
    python -m ates_model.mapping predict out/final DEST name:S,W,N,E [name:S,W,N,E ...]

train fits the final model on every labelled pixel. Stage 2 learns from
stage-1 probabilities that are out of fold (the cached kNNDM folds), as in
`stack`, so it sees the kind of probabilities it will get on new ground.

predict cuts each box into CHUNK_M squares on a 30 m UTM grid, with a margin
so window features and context see past the edge, runs both stages, and
writes DEST/{z}/{x}/{y}.png (colours as Avalanche Canada's ATES maps; no
data and water transparent).
"""
from __future__ import annotations

import math
import os
import pickle
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy.ndimage import uniform_filter

from . import drainage, features
from .folds import buffered_train
from .grid import MARGIN_M, RES, Grid, fetch_landcover, fetch_mrdem, utm_epsg
from .models import GBM
from .stack import WINDOWS, context, stage2_features

CHUNK_M = 15_000
MG = math.ceil(MARGIN_M / RES)  # margin in whole pixels, so chunk cores tile exactly
ZOOMS = "8-13"
COLOURS = "0 0 0 0 0\n1 63 174 73 255\n2 31 111 209 255\n3 17 17 17 255\n"


def train(path: Path, out: Path) -> None:
    d = np.load(path)
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    y, xy, area = d["y"], d["xy"], d["area"]
    folds = pickle.loads(path.with_name("folds-knndm-5-1000.pkl").read_bytes())
    p_oof = np.full((len(y), 3), np.nan, np.float32)
    ctx = {}
    for k, tr, test in folds.splits(xy):
        t = time.time()
        near = ~buffered_train(xy, test, folds.buffer_m)
        m = GBM().fit({n: v[tr] for n, v in X.items()}, y[tr])
        p = np.full((len(y), 3), np.nan, np.float32)
        p[near] = m.predict_proba({n: v[near] for n, v in X.items()})
        p_oof[test] = p[test]
        for n, v in context(p, near, xy, area).items():
            ctx.setdefault(n, np.full(len(y), np.nan, np.float32))[test] = v[test]
        print(f"  fold {k} in {time.time() - t:.0f} s", file=sys.stderr)
    rows = np.arange(len(y))
    stage2 = GBM().fit(stage2_features(X, p_oof, ctx, rows), y)
    stage1 = GBM().fit(X, y)
    out.mkdir(parents=True, exist_ok=True)
    (out / "model.pkl").write_bytes(pickle.dumps({"stage1": stage1, "stage2": stage2}))
    print(f"wrote {out / 'model.pkl'}", file=sys.stderr)


def chunks(s: float, w: float, n: float, e: float) -> list[Grid]:
    """Grids of CHUNK_M (plus margin) covering the box, in its UTM zone."""
    epsg = utm_epsg((w + e) / 2, (s + n) / 2)
    tx = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)
    xs, ys = tx.transform([w, w, e, e], [s, n, s, n])
    x0, x1 = math.floor(min(xs) / CHUNK_M) * CHUNK_M, math.ceil(max(xs) / CHUNK_M) * CHUNK_M
    y0, y1 = math.floor(min(ys) / CHUNK_M) * CHUNK_M, math.ceil(max(ys) / CHUNK_M) * CHUNK_M
    side = round(CHUNK_M / RES) + 2 * MG
    return [Grid(epsg, cx - MG * RES, cy + CHUNK_M + MG * RES, side, side, RES)
            for cx in range(x0, x1, CHUNK_M) for cy in range(y0, y1, CHUNK_M)]


def windowed(proba: np.ndarray, ok: np.ndarray) -> dict:
    """The stack context features on a full 30 m raster: training windows are
    w cells of 60 m, so 2w pixels here."""
    cnt = {w: uniform_filter(ok.astype(np.float32), 2 * w, mode="constant") for w in WINDOWS}
    out = {}
    for c in range(3):
        pc = np.where(ok, proba[..., c], 0).astype(np.float32)
        for w in WINDOWS:
            out[f"ctx_p{c + 1}_{w}"] = uniform_filter(pc, 2 * w, mode="constant") / np.maximum(cnt[w], 1e-6)
    return out


def predict_chunk(grid: Grid, model_path: Path, work: Path, out: Path) -> str:
    if out.exists():
        return "cached"
    import rasterio
    m = pickle.loads(model_path.read_bytes())
    for g in (m["stage1"], m["stage2"]):
        for b in g.models:
            b.set_params(n_jobs=int(os.environ.get("GBM_THREADS", 1)))
    tag = f"{grid.epsg}_{int(grid.x0)}_{int(grid.y0)}"
    dtm = fetch_mrdem(grid, "dtm", work / "dtm" / f"{tag}.tif")
    ok = np.isfinite(dtm)
    cls = np.zeros(grid.shape, np.uint8)
    if ok.sum() > 0:
        dsm = fetch_mrdem(grid, "dsm", work / "dsm" / f"{tag}.tif")
        z = np.where(ok, dtm, np.nanmin(dtm))
        lc = fetch_landcover(grid, work / "landcover" / f"{tag}.tif")
        feats = features.compute(dtm, dsm, grid.res, flow=drainage.flow(z), landcover=lc)
        idx = np.nonzero(ok.ravel())[0]
        X = {k: v.ravel()[idx] for k, v in feats.items()}
        p1 = np.full(grid.shape + (3,), np.nan, np.float32)
        p1.reshape(-1, 3)[idx] = m["stage1"].predict_proba(X)
        ctx = windowed(p1, ok)
        rows = np.arange(len(idx))
        X2 = stage2_features(X, p1.reshape(-1, 3)[idx], {k: v.ravel()[idx] for k, v in ctx.items()}, rows)
        p2 = m["stage2"].predict_proba(X2)
        flat = cls.ravel()
        flat[idx] = p2.argmax(1) + 1
        water = feats.get("lc_water")
        if water is not None:
            cls[water > 0.5] = 0
    # Keep the core only: the margin is there for the windows.
    core = cls[MG:-MG, MG:-MG]
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.tif")
    with rasterio.open(tmp, "w", driver="GTiff", height=core.shape[0], width=core.shape[1], count=1,
                       dtype="uint8", crs=grid.crs, nodata=0, compress="deflate",
                       transform=rasterio.transform.from_origin(grid.x0 + MG * RES, grid.y0 - MG * RES, RES, RES)) as dst:
        dst.write(core, 1)
    tmp.rename(out)
    return f"{int((core > 0).sum())} px"


def predict(model_dir: Path, dest: Path, boxes: dict, work: Path, workers: int) -> None:
    model_path = model_dir / "model.pkl"
    tiles_tmp = model_dir / "tiles"
    shutil.rmtree(tiles_tmp, ignore_errors=True)
    for name, box in boxes.items():
        grids = chunks(*box)
        cdir = model_dir / "chunks" / name
        t = time.time()
        with ProcessPoolExecutor(workers) as ex:
            futs = {ex.submit(predict_chunk, g, model_path, work, cdir / f"{g.epsg}_{int(g.x0)}_{int(g.y0)}.tif"): g
                    for g in grids}
            for i, f in enumerate(as_completed(futs), 1):
                print(f"  {name}: {i}/{len(grids)} chunks ({f.result()}), {time.time() - t:.0f} s", file=sys.stderr)
        vrt, rgba = model_dir / f"{name}.vrt", model_dir / f"{name}-rgba.tif"
        colours = model_dir / "colours.txt"
        colours.write_text(COLOURS)
        subprocess.run(["gdalbuildvrt", "-q", "-overwrite", "-srcnodata", "0", "-vrtnodata", "0", str(vrt),
                        *sorted(map(str, cdir.glob("*.tif")))], check=True)
        subprocess.run(["gdaldem", "color-relief", "-q", "-alpha", "-nearest_color_entry", "-co", "COMPRESS=DEFLATE",
                        str(vrt), str(colours), str(rgba)], check=True)
        subprocess.run(["gdal2tiles.py", "-q", "--xyz", "-z", ZOOMS, "-r", "near", "-w", "none",
                        "--processes", str(workers), str(rgba), str(tiles_tmp / name)], check=True)
    dest.mkdir(parents=True, exist_ok=True)
    for name in boxes:
        shutil.copytree(tiles_tmp / name, dest, dirs_exist_ok=True)
    print(f"tiles in {dest}", file=sys.stderr)


def main(argv=None):
    argv = argv or sys.argv[1:]
    cmd, model_dir = argv[0], Path(argv[1])
    data = Path(os.environ.get("ATES_DATASET", "data/dataset.npz"))
    if cmd == "train":
        train(data, model_dir)
    elif cmd == "predict":
        boxes = {}
        for spec in argv[3:]:
            name, b = spec.split(":")
            boxes[name] = tuple(float(v) for v in b.split(","))
        workers = int(os.environ.get("MAP_WORKERS", 2))
        predict(model_dir, Path(argv[2]), boxes, data.parent / "cache" / "map", workers)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
