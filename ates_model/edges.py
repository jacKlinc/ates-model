"""Edge features: where on the ground a mapper would draw a zone boundary.

The label-ceiling experiment (experiments/2026-12-15-label-ceiling) found
the model's zone edges sit further from the drawn ones than drawing error
explains. Mappers put edges on things they can see: slope breaks, ridge
crests, gully bottoms and the tree line. These features measure how far a
pixel is from each, signed where "which side" matters:

- slope_dist_{20,25,30,35,40}: signed metres to where the 90 m mean slope
  crosses that angle (+ on the steep side, - on the gentle side);
- slope_break, slope_break_max_150: how fast the smoothed slope changes
  (degrees per 100 m), and its maximum nearby;
- dist_channel, dist_ridge: metres to the nearest drainage line (at least
  CHANNEL_M2 draining through it) and to the nearest ridge line (the same
  on the upside-down DEM);
- hillslope_pos: 0 on a channel, 1 on a ridge;
- forest_edge: signed metres to the edge of continuous forest (+ inside);

all clipped to +/- CLIP_M.
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import distance_transform_edt, maximum_filter, uniform_filter

from . import drainage
from .features import slope_aspect

THRESHOLDS = (20, 25, 30, 35, 40)
CHANNEL_M2 = 45_000.0
CLIP_M = 1000.0
TREE_M = 5.0


def signed_distance(inside: np.ndarray, res: float) -> np.ndarray:
    """Metres to the edge of `inside`: positive inside, negative outside, clipped."""
    if inside.all() or not inside.any():
        return np.full(inside.shape, CLIP_M if inside.all() else -CLIP_M, np.float32)
    d = distance_transform_edt(inside) * res - distance_transform_edt(~inside) * res
    return np.clip(d, -CLIP_M, CLIP_M).astype(np.float32)


def distance_to(mask: np.ndarray, res: float) -> np.ndarray:
    if not mask.any():
        return np.full(mask.shape, CLIP_M, np.float32)
    return np.minimum(distance_transform_edt(~mask) * res, CLIP_M).astype(np.float32)


def lines(z: np.ndarray, res: float) -> np.ndarray:
    """Cells with at least CHANNEL_M2 draining through them."""
    recv, order = drainage.flow(z)
    acc = drainage.accumulation(recv, order).reshape(z.shape)
    return acc * res * res >= CHANNEL_M2


def compute(z: np.ndarray, canopy_h: np.ndarray, res: float) -> dict[str, np.ndarray]:
    """Edge features for filled DEM z and canopy height (m)."""
    slope, _ = slope_aspect(z, res)
    smooth = uniform_filter(slope, max(1, int(round(90 / res)) | 1))
    f = {f"slope_dist_{t}": signed_distance(smooth >= t, res) for t in THRESHOLDS}
    gy, gx = np.gradient(uniform_filter(slope, max(1, int(round(150 / res)) | 1)), res)
    f["slope_break"] = (np.hypot(gx, gy) * 100).astype(np.float32)
    f["slope_break_max_150"] = maximum_filter(f["slope_break"], max(1, int(round(150 / res)) | 1))
    dc = distance_to(lines(z, res), res)
    dr = distance_to(lines(-z, res), res)
    f["dist_channel"], f["dist_ridge"] = dc, dr
    f["hillslope_pos"] = (dc / np.maximum(dc + dr, res)).astype(np.float32)
    forest = uniform_filter((canopy_h >= TREE_M).astype(np.float32), 3) > 0.5
    f["forest_edge"] = signed_distance(forest, res)
    return f


def cached(z: np.ndarray, canopy_h: np.ndarray, res: float, out) -> dict[str, np.ndarray]:
    """compute(), cached at out (.npz)."""
    if out.exists():
        with np.load(out) as d:
            return {k: d[k] for k in d.files}
    f = compute(z, canopy_h, res)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.npz")
    np.savez_compressed(tmp, **f)
    tmp.replace(out)
    return f
