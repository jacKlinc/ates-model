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

from .folds import buffered_train
from .grid import MARGIN_M, RES, Grid, utm_epsg
from .models import GBM
from .predict import classes, load_model, probabilities
from .stack import context, stage2_features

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


def predict_chunk(grid: Grid, model_path: Path, work: Path, out: Path) -> str:
    """Classes for one chunk's core (most likely class; water and no data 0), as a GeoTIFF at out."""
    if out.exists():
        return "cached"
    import rasterio
    proba, water = probabilities(grid, load_model(model_path), work)
    cls = classes(proba, grid.res)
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
        jobs = [(g, model_path, work, cdir / f"{g.epsg}_{int(g.x0)}_{int(g.y0)}.tif") for g in grids]
        if workers <= 1:  # in this process: easier to debug and to test
            done = (predict_chunk(*j) for j in jobs)
        else:
            ex = ProcessPoolExecutor(workers)
            done = (f.result() for f in as_completed([ex.submit(predict_chunk, *j) for j in jobs]))
        for i, msg in enumerate(done, 1):
            print(f"  {name}: {i}/{len(grids)} chunks ({msg}), {time.time() - t:.0f} s", file=sys.stderr)
        if workers > 1:
            ex.shutdown()
        tile_chunks(cdir, model_dir, name, COLOURS, tiles_tmp / name, workers)
    dest.mkdir(parents=True, exist_ok=True)
    for name in boxes:
        shutil.copytree(tiles_tmp / name, dest, dirs_exist_ok=True)
    print(f"tiles in {dest}", file=sys.stderr)


def tile_chunks(cdir: Path, out_dir: Path, name: str, colours: str, tiles: Path, workers: int, zooms: str = None) -> None:
    """XYZ tiles at `tiles` from the class GeoTIFFs in cdir, coloured by a
    gdaldem colour table (class R G B A per line; 0 is no data)."""
    vrt, rgba = out_dir / f"{name}.vrt", out_dir / f"{name}-rgba.tif"
    table = out_dir / f"{name}-colours.txt"
    table.write_text(colours)
    subprocess.run(["gdalbuildvrt", "-q", "-overwrite", "-srcnodata", "0", "-vrtnodata", "0", str(vrt),
                    *sorted(map(str, cdir.glob("*.tif")))], check=True)
    subprocess.run(["gdaldem", "color-relief", "-q", "-alpha", "-nearest_color_entry", "-co", "COMPRESS=DEFLATE",
                    str(vrt), str(table), str(rgba)], check=True)
    subprocess.run(["gdal2tiles.py", "-q", "--xyz", "-z", zooms or ZOOMS, "-r", "near", "-w", "none",
                    "--processes", str(workers), str(rgba), str(tiles)], check=True)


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
