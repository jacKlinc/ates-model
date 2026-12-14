"""Run the final two-stage model on any grid, and turn probabilities into classes.

Class rules, applied after the model (no retraining):
  - weights: scale the challenging and complex probabilities before picking
    the most likely class. Above 1 leans towards the higher rating.
  - complex buffer: rate every pixel within buffer_m of predicted complex
    terrain complex too.
"""
from __future__ import annotations

import os
import pickle
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter, uniform_filter

from . import drainage, features
from .grid import Grid, fetch_landcover, fetch_mrdem
from .stack import WINDOWS, stage2_features

# The setting the map uses: see README, "Leaning towards the higher rating".
SAFE = {"weights": (1.6, 1.8), "buffer_m": 60}


def load_model(path: Path) -> dict:
    m = pickle.loads(Path(path).read_bytes())
    for g in (m["stage1"], m["stage2"]):
        for b in g.models:
            b.set_params(n_jobs=int(os.environ.get("GBM_THREADS", 1)))
    return m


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


def probabilities(grid: Grid, model: dict, work: Path):
    """(proba (rows, cols, 3) with NaN off the DEM, water fraction) on grid."""
    tag = f"{grid.epsg}_{int(grid.x0)}_{int(grid.y0)}_{grid.nrows}x{grid.ncols}"
    dtm = fetch_mrdem(grid, "dtm", work / "dtm" / f"{tag}.tif")
    ok = np.isfinite(dtm)
    p2 = np.full(grid.shape + (3,), np.nan, np.float32)
    water = np.zeros(grid.shape, np.float32)
    if not ok.any():
        return p2, water
    dsm = fetch_mrdem(grid, "dsm", work / "dsm" / f"{tag}.tif")
    z = np.where(ok, dtm, np.nanmin(dtm))
    lc = fetch_landcover(grid, work / "landcover" / f"{tag}.tif")
    feats = features.compute(dtm, dsm, grid.res, flow=drainage.flow(z), landcover=lc)
    idx = np.nonzero(ok.ravel())[0]
    X = {k: v.ravel()[idx] for k, v in feats.items()}
    p1 = np.full(grid.shape + (3,), np.nan, np.float32)
    p1.reshape(-1, 3)[idx] = model["stage1"].predict_proba(X)
    ctx = windowed(p1, ok)
    X2 = stage2_features(X, p1.reshape(-1, 3)[idx], {k: v.ravel()[idx] for k, v in ctx.items()}, np.arange(len(idx)))
    p2.reshape(-1, 3)[idx] = model["stage2"].predict_proba(X2)
    return p2, feats.get("lc_water", water)


def classes(proba: np.ndarray, res: float, weights=(1.0, 1.0), buffer_m: float = 0) -> np.ndarray:
    """uint8 classes 1-3 (0 where there is no prediction) from a probability raster."""
    ok = np.isfinite(proba[..., 0])
    cls = (np.where(ok[..., None], proba, 0) * np.array([1.0, *weights])).argmax(-1).astype(np.uint8) + 1
    cls[~ok] = 0
    if buffer_m:
        r = int(round(buffer_m / res))
        near = maximum_filter((cls == 3).astype(np.uint8), 2 * r + 1) > 0
        cls[near & ok] = 3
    return cls
