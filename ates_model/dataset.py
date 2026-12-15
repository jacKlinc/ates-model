"""Build the training table: one row per sampled labelled pixel.

Per area: a 30 m UTM grid, Copernicus elevation, the ATES zones burnt in,
the features, and drainage blocks. Labelled pixels are sampled every
`stride` pixels each way (60 m by default): neighbours 30 m apart add little
but rows.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from pyproj import Transformer

from . import drainage, features
from .grid import ALBERS, MRDEM_CREDIT, WORLDCOVER_CREDIT, fetch_landcover, fetch_mrdem, grid_for, burn_labels
from .labels import REGIONS, Area, load_areas

REGION_CODES = {"sea-to-sky": 0, "rockies": 1, "east-columbias": 2, "elsewhere": 3}
BLOCK_AREA_M2 = 2e6
# Block ids are area id * this + basin id, unique across areas.
BLOCK_STRIDE = 100_000


# Optional feature groups, by name: function(z filled, canopy height, res, cache path) -> features.
def _runout(z, canopy, res, out):
    from . import runout
    return runout.cached(z, canopy, res, out, workers=int(os.environ.get("FLOWPY_WORKERS", 0)))


def _edges(z, canopy, res, out):
    from . import edges
    return edges.cached(z, canopy, res, out)


EXTRAS = {"runout": _runout, "edges": _edges}


def extra_features(extras, dtm, dsm, res, work: Path, area_id) -> dict:
    """The named EXTRAS groups' features for one grid, each cached under work/<name>/."""
    if not extras:
        return {}
    z = features._fill(dtm)
    canopy = np.clip(features._fill(dsm) - z, 0, 60)
    out = {}
    for name in extras:
        out.update(EXTRAS[name](z, canopy, res, work / name / f"{area_id}.npz"))
    return out


def area_layers(area: Area, work: Path, extras: tuple = ()):
    """grid, labels, features and blocks for one area, with the named EXTRAS groups."""
    grid = grid_for(area)
    dtm = fetch_mrdem(grid, "dtm", work / "dtm" / f"{area.id}.tif")
    dsm = fetch_mrdem(grid, "dsm", work / "dsm" / f"{area.id}.tif")
    y = burn_labels(area, grid)
    z = np.where(np.isfinite(dtm), dtm, np.nanmin(dtm))
    fl = drainage.flow(z)
    lc = fetch_landcover(grid, work / "landcover" / f"{area.id}.tif")
    extra = extra_features(extras, dtm, dsm, grid.res, work, area.id)
    feats = features.compute(dtm, dsm, grid.res, flow=fl, landcover=lc, extra=extra)
    blocks = drainage.basins(z, grid.res, BLOCK_AREA_M2, flow_=fl)
    blocks[~np.isfinite(dtm)] = -1
    return grid, y, feats, blocks, dtm


def build_area(area: Area, work: Path, stride: int, extras: tuple = ()) -> dict:
    grid, y, feats, blocks, z = area_layers(area, work, extras)
    ok = (y > 0) & ~np.isnan(z) & (blocks >= 0)
    for f in feats.values():
        ok &= np.isfinite(f)
    sub = np.zeros_like(ok)
    sub[::stride, ::stride] = True
    rows, cols = np.nonzero(ok & sub)
    # Distance to the nearest pixel of another class (not a feature: for
    # measuring how much error sits on hand-drawn zone boundaries).
    from scipy.ndimage import distance_transform_edt
    bd = np.full(y.shape, np.inf, np.float32)
    for c in (1, 2, 3):
        other = (y > 0) & (y != c)
        if other.any():
            d = distance_transform_edt(~other) * grid.res
            bd = np.where(y == c, np.minimum(bd, d), bd)
    return {
        "area": np.full(rows.size, area.id, np.int32),
        "region": np.full(rows.size, REGION_CODES[area.region], np.int8),
        "block": (area.id * BLOCK_STRIDE + blocks[rows, cols]).astype(np.int64),
        "xy": grid.albers(rows, cols).astype(np.float64),
        "y": y[rows, cols],
        "boundary_m": bd[rows, cols].astype(np.float32),
        **{f"f_{k}": v[rows, cols] for k, v in feats.items()},
    }


def prediction_points(n: int = 20000, seed: int = 0) -> np.ndarray:
    """Random points over the regions the map will cover, in BC Albers."""
    rng = np.random.default_rng(seed)
    boxes = list(REGIONS.values())
    # Share points by box area so density is even.
    areas = np.array([(n_ - s) * (e - w) * np.cos(np.radians((s + n_) / 2)) for s, w, n_, e in boxes])
    counts = rng.multinomial(n, areas / areas.sum())
    lon, lat = [], []
    for (s, w, n_, e), c in zip(boxes, counts):
        lat.append(rng.uniform(s, n_, c))
        lon.append(rng.uniform(w, e, c))
    tx = Transformer.from_crs("EPSG:4326", ALBERS, always_xy=True)
    x, y = tx.transform(np.concatenate(lon), np.concatenate(lat))
    return np.column_stack([x, y])


def build(data: Path, work: Path, out: Path, stride: int = 2, workers: int = 6, extras: tuple = ()) -> None:
    areas = load_areas(data)
    print(f"{len(areas)} areas with zones", file=sys.stderr)
    parts, failed = [], []
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        futs = {ex.submit(build_area, a, work, stride, tuple(extras)): a for a in areas}
        for i, fut in enumerate(as_completed(futs), 1):
            a = futs[fut]
            try:
                parts.append(fut.result())
            except Exception as e:  # one bad area shouldn't stop the build
                failed.append({"id": a.id, "name": a.name, "error": str(e)[:200]})
            if i % 10 == 0 or i == len(areas):
                print(f"  {i}/{len(areas)} areas, {time.time() - t0:.0f} s", file=sys.stderr)
    table = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, **table, pred_xy=prediction_points())
    names = {a.id: {"name": a.name, "region": a.region} for a in areas}
    out.with_suffix(".json").write_text(json.dumps(
        {"areas": names, "failed": failed, "stride": stride, "block_area_m2": BLOCK_AREA_M2,
         "features": sorted(k[2:] for k in table if k.startswith("f_")), "dem": MRDEM_CREDIT, "landcover": WORLDCOVER_CREDIT, "extras": list(extras)}, indent=1))
    print(f"{table['y'].size} pixels from {len(parts)} areas; {len(failed)} failed", file=sys.stderr)
