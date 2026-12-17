"""Per-area rasters for the U-Net: the baseline's 57 features, labels and kNNDM folds.

For each area: the same layers dataset.build uses (dataset.area_layers),
cropped to the labelled pixels plus PAD pixels. Each labelled pixel gets the
cached kNNDM fold of the nearest table pixel (table pixels are every second
pixel, so at most ~42 m away); unlabelled pixels get -1. (The cached folds
don't follow the table's current drainage-block ids exactly, so folds are
read per pixel rather than per block.) The table rows inside the area are stored with their
row/column, so predictions can be read back at exactly the pixels the GBM is
scored on. Features are standardised with the table's mean and std and
stored as float16.

    ATES_DATA=path/to/ates uv run python experiments/2026-12-16-unet/rasters.py data/unet
"""
import json
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from ates_model import dataset
from ates_model.labels import load_areas
from ates_model.smooth import rowcol

PAD = 32  # pixels (~1 km) of context around the labelled extent


def one(area, work: Path, out: Path, names, mean, std, rows, xy, row_fold):
    grid, y, feats, blocks, dtm = dataset.area_layers(area, work)
    lab = np.argwhere(y > 0)
    r0, c0 = np.maximum(lab.min(0) - PAD, 0)
    r1, c1 = np.minimum(lab.max(0) + PAD + 1, y.shape)
    X = np.stack([np.nan_to_num((feats[n][r0:r1, c0:c1] - m) / s) for n, m, s in zip(names, mean, std)])
    yy = y[r0:r1, c0:c1]
    valid = np.isfinite(dtm[r0:r1, c0:c1])
    r, c = rowcol(grid, xy)
    rc = np.column_stack([r - r0, c - c0])
    fold = np.full(yy.shape, -1, np.int8)
    lab = np.argwhere(yy > 0)
    _, nearest = cKDTree(rc).query(lab)
    fold[lab[:, 0], lab[:, 1]] = row_fold[nearest]
    np.savez(out / f"{area.id}.npz", X=X.astype(np.float16), y=yy, fold=fold, valid=valid,
             rows=rows, rc=rc.astype(np.int32))
    return area.id, X.shape


def main(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    d = np.load("data/dataset.npz")
    folds = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes())
    names = sorted(k[2:] for k in d.files if k.startswith("f_"))
    mean = [float(np.nanmean(d[f"f_{n}"])) for n in names]
    std = [float(np.nanstd(d[f"f_{n}"])) or 1.0 for n in names]
    (out / "meta.json").write_text(json.dumps({"features": names, "mean": mean, "std": std, "pad": PAD}))
    area_of = d["area"]
    areas = load_areas(Path(os.environ["ATES_DATA"]))
    work = Path("data/cache")
    with ProcessPoolExecutor(int(os.environ.get("WORKERS", 3))) as ex:
        futs = []
        for a in areas:
            rows = np.flatnonzero(area_of == a.id)
            futs.append(ex.submit(one, a, work, out, names, mean, std, rows, d["xy"][rows], folds.fold[rows]))
        for i, f in enumerate(futs, 1):
            aid, shape = f.result()
            if i % 25 == 0:
                print(f"  {i}/{len(futs)} areas", file=sys.stderr)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
