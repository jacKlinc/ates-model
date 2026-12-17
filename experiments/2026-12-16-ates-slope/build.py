"""Baseline table plus the ATES slope-distribution features, at the
baseline's exact pixels and in its row order (so no align step).

Recomputes each area's layers (dataset.area_layers, from cached rasters),
computes ates_slope.compute from its slope and 3 x 3 canopy cover, and reads
the values at the baseline's rows.

    ATES_DATA=path/to/ates uv run python experiments/2026-12-16-ates-slope/build.py data/dataset-ates-slope.npz

With --chm, forest density is CHMv2's numeric cover (the share of 5 m
sub-cells with canopy of at least 5 m, cached by the canopy experiment at
data/cache/chm, band 3), averaged over 3 x 3, with soft classes.
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from ates_model import ates_slope, dataset
from ates_model.labels import load_areas
from ates_model.smooth import rowcol


def one(area, xy, chm):
    grid, y, feats, blocks, dtm = dataset.area_layers(area, Path("data/cache"))
    if chm:
        import rasterio
        from scipy.ndimage import uniform_filter
        with rasterio.open(f"data/cache/chm/{area.id}.tif") as ds:
            cover = ds.read(3).astype(np.float32)
        assert cover.shape == dtm.shape, f"area {area.id}: CHMv2 grid differs"
        f = ates_slope.compute(feats["slope"], uniform_filter(np.nan_to_num(cover), 3), grid.res, soft=True)
    else:
        f = ates_slope.compute(feats["slope"], feats["cover_90"], grid.res)
    r, c = rowcol(grid, xy)
    return area.id, {k: v[r, c] for k, v in f.items()}, y[r, c]


def main(out: Path, chm: bool = False):
    base = np.load("data/dataset.npz")
    cols = {k: base[k] for k in base.files}
    area_of = base["area"]
    new = {}
    with ProcessPoolExecutor(int(os.environ.get("WORKERS", 4))) as ex:
        futs = {}
        for a in load_areas(Path(os.environ["ATES_DATA"])):
            rows = np.flatnonzero(area_of == a.id)
            futs[ex.submit(one, a, base["xy"][rows], chm)] = rows
        for i, (fu, rows) in enumerate(futs.items(), 1):
            aid, f, y = fu.result()
            assert np.array_equal(y, base["y"][rows]), f"area {aid}: labels differ from the table"
            for k, v in f.items():
                new.setdefault(k, np.full(len(area_of), np.nan, np.float32))[rows] = v
            if i % 25 == 0:
                print(f"  {i}/{len(futs)} areas", file=sys.stderr)
    for k, v in new.items():
        cols[f"f_{k}"] = v
    np.savez(out, **cols)
    print(f"{len(new)} features added; NaN share: " +
          ", ".join(f"{k} {np.isnan(v).mean():.2f}" for k, v in new.items() if np.isnan(v).mean() > 0.01), file=sys.stderr)


if __name__ == "__main__":
    main(Path(sys.argv[1]), "--chm" in sys.argv[2:])
