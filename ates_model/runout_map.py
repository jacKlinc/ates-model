"""Map modelled avalanche release areas and runout over whole regions, as XYZ
tiles for the web map.

    python -m ates_model.runout_map OUT DEST name:S,W,N,E [name:S,W,N,E ...]

Each box is cut into the same chunks as the ATES map (mapping.chunks: 15 km
squares on a 30 m UTM grid with a 2 km margin). For each chunk it runs
AutoATES v2.0's potential release areas and Flow-Py runout with AutoATES's
settings (runout.py) on the MRDEM bare-ground model, with canopy height from
the surface model, and classes the chunk's core:

    1  release area: PRA's binary release cells
    2  runout: reached by a Flow-Py path from a release cell, not itself one

Paths starting outside the margin are not followed, so runout longer than
2 km into a chunk is cut short. The classes go to OUT/chunks/<name>/ and the
tiles to DEST/{z}/{x}/{y}.png (release dark red, runout salmon, the rest
transparent). This is AutoATES's runout model, not observed avalanche paths.

Elevation and canopy come from the same cache as the ATES map
(data/cache/map), so after a map run only Flow-Py and PRA need computing:
about a minute per chunk on 8 cores. MAP_WORKERS chunks run at once (each
Flow-Py run uses FLOWPY_WORKERS threads, 0 for all cores).
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from . import features, runout
from .grid import RES, Grid, fetch_mrdem
from .mapping import MG, chunks, tile_chunks

COLOURS = "0 0 0 0 0\n1 165 15 40 255\n2 245 150 120 255\n"
RELEASE, RUNOUT = 1, 2


def classify(f: dict, ok: np.ndarray) -> np.ndarray:
    """uint8 classes from runout.compute's features: release, runout, else 0."""
    cls = np.zeros(ok.shape, np.uint8)
    cls[f["fp_count"] > 0] = RUNOUT
    cls[f["pra"] == 1] = RELEASE
    cls[~ok] = 0
    return cls


def runout_chunk(grid: Grid, work: Path, out: Path, flowpy_workers: int = 0) -> str:
    """Classes for one chunk's core as a GeoTIFF at out."""
    if out.exists():
        return "cached"
    import rasterio
    # The ATES map's cache names chunks without their size.
    tag = f"{grid.epsg}_{int(grid.x0)}_{int(grid.y0)}"
    dtm = fetch_mrdem(grid, "dtm", work / "dtm" / f"{tag}.tif")
    ok = np.isfinite(dtm)
    if ok.any():
        z = features._fill(dtm)
        canopy = np.clip(features._fill(fetch_mrdem(grid, "dsm", work / "dsm" / f"{tag}.tif")) - z, 0, 60)
        cls = classify(runout.compute(z, canopy, grid.res, flowpy_workers), ok)
    else:
        cls = np.zeros(grid.shape, np.uint8)
    core = cls[MG:-MG, MG:-MG]
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.tif")
    with rasterio.open(tmp, "w", driver="GTiff", height=core.shape[0], width=core.shape[1], count=1,
                       dtype="uint8", crs=grid.crs, nodata=0, compress="deflate",
                       transform=rasterio.transform.from_origin(grid.x0 + MG * RES, grid.y0 - MG * RES, RES, RES)) as dst:
        dst.write(core, 1)
    tmp.rename(out)
    return f"{int((core == RELEASE).sum())} release, {int((core == RUNOUT).sum())} runout px"


def build(out_dir: Path, dest: Path, boxes: dict, work: Path, workers: int, flowpy_workers: int = 0) -> None:
    tiles_tmp = out_dir / "tiles"
    shutil.rmtree(tiles_tmp, ignore_errors=True)
    for name, box in boxes.items():
        grids = chunks(*box)
        cdir = out_dir / "chunks" / name
        t = time.time()
        jobs = [(g, work, cdir / f"{g.epsg}_{int(g.x0)}_{int(g.y0)}.tif", flowpy_workers) for g in grids]
        if workers <= 1:
            done = (runout_chunk(*j) for j in jobs)
        else:
            ex = ProcessPoolExecutor(workers)
            done = (f.result() for f in as_completed([ex.submit(runout_chunk, *j) for j in jobs]))
        for i, msg in enumerate(done, 1):
            print(f"  {name}: {i}/{len(grids)} chunks ({msg}), {time.time() - t:.0f} s", file=sys.stderr)
        if workers > 1:
            ex.shutdown()
        tile_chunks(cdir, out_dir, name, COLOURS, tiles_tmp / name, max(workers, 1))
    dest.mkdir(parents=True, exist_ok=True)
    for name in boxes:
        shutil.copytree(tiles_tmp / name, dest, dirs_exist_ok=True)
    print(f"tiles in {dest}", file=sys.stderr)


def main(argv=None):
    argv = argv or sys.argv[1:]
    if len(argv) < 3:
        raise SystemExit(__doc__)
    boxes = {}
    for spec in argv[2:]:
        name, b = spec.split(":")
        boxes[name] = tuple(float(v) for v in b.split(","))
    data = Path(os.environ.get("ATES_DATASET", "data/dataset.npz"))
    build(Path(argv[0]), Path(argv[1]), boxes, data.parent / "cache" / "map",
          int(os.environ.get("MAP_WORKERS", 1)), int(os.environ.get("FLOWPY_WORKERS", 0)))


if __name__ == "__main__":
    main()
