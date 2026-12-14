"""Out-of-fold predictions with the class probabilities smoothed over a window.

ATES zones are drawn by hand at about 1:50,000, so a pixel's class depends on
its surroundings more than a per-pixel model sees. For each fold, the fold's
model predicts every pixel of each area around the fold's test pixels; the
probabilities are averaged over a square window and the class read off at
the test pixels. Pixels in the window are within the window's half-width of
a test pixel, so they are inside the CV buffer and never trained on.
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from scipy.ndimage import uniform_filter

from . import dataset
from .grid import ALBERS
from .labels import load_areas


def rowcol(grid, xy):
    tx = Transformer.from_crs(ALBERS, grid.crs, always_xy=True)
    x, y = tx.transform(xy[:, 0], xy[:, 1])
    r, c = rasterio.transform.rowcol(grid.transform, x, y)
    return np.asarray(r), np.asarray(c)


def smoothed_oof(models, fold, area, xy, data: Path, work: Path, windows=(1, 3, 5, 7, 11, 15), threads=2):
    """{window: predicted class per pixel} from per-fold models and fold ids."""
    areas = {a.id: a for a in load_areas(data)}
    out = {w: np.zeros(len(area), np.uint8) for w in windows}
    ids = np.unique(area)
    t0 = time.time()

    def one(aid):
        sel_area = np.flatnonzero(area == aid)
        grid, _, feats, _, dtm = dataset.area_layers(areas[int(aid)], work)
        r, c = rowcol(grid, xy[sel_area])
        valid = np.isfinite(dtm)
        res = {}
        for f in np.unique(fold[sel_area]):
            m = models[int(f)]
            idx = sel_area[fold[sel_area] == f]
            rr, cc = r[fold[sel_area] == f], c[fold[sel_area] == f]
            pad = max(windows) // 2 + 1
            r0, r1 = max(rr.min() - pad, 0), min(rr.max() + pad + 1, grid.nrows)
            c0, c1 = max(cc.min() - pad, 0), min(cc.max() + pad + 1, grid.ncols)
            win_valid = valid[r0:r1, c0:c1]
            X = {k: v[r0:r1, c0:c1][win_valid] for k, v in feats.items()}
            p = m.predict_proba(X)
            prob = np.zeros((p.shape[1], r1 - r0, c1 - c0), np.float32)
            prob[:, win_valid] = p.T
            for w in windows:
                s = prob if w == 1 else np.stack([uniform_filter(q, w, mode="nearest") for q in prob])
                cls = m.model.classes_[s[:, rr - r0, cc - c0].argmax(0)]
                res.setdefault(w, []).append((idx, cls.astype(np.uint8)))
        return res

    with ThreadPoolExecutor(threads) as ex:
        for i, res in enumerate(ex.map(one, ids), 1):
            for w, parts in res.items():
                for idx, cls in parts:
                    out[w][idx] = cls
            if i % 25 == 0 or i == len(ids):
                print(f"    smoothing: {i}/{len(ids)} areas, {time.time() - t0:.0f} s", file=sys.stderr)
    return out
