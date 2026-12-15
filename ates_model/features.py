"""Per-pixel features from MRDEM bare-ground (DTM) and surface (DSM) elevation.

Groups:
- local terrain: slope, aspect, curvature, and slope smoothed or maxed over
  several window sizes;
- terrain position: elevation minus the mean around it, at several radii,
  and local relief;
- forest: canopy height (DSM - DTM) and canopy cover over windows;
- release areas: open slopes of 30-50 degrees (a cheap stand-in for
  AutoATES's PRA), and how much of the neighbourhood they cover;
- overhead exposure, by routing down the D8 drainage tree: how much release
  area drains through a pixel, the steepest alpha angle (elevation drop over
  path length) from any release area above it, and the path length to it.
  Alpha is what AutoATES's runout thresholds (18/24/33 degrees) use.
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import distance_transform_edt, maximum_filter, minimum_filter, uniform_filter

from . import drainage

RELEASE_MIN, RELEASE_MAX = 30.0, 50.0
OPEN_CANOPY_M = 5.0
# Widest window any feature looks across is 1500 m, so 750 m either side.
# The CV buffer must be at least this. (Features over a ~10 km setting were
# tried and dropped: they cost Sea to Sky 0.03 macro F1.)
MAX_REACH_M = 750.0


def _fill(z):
    bad = ~np.isfinite(z)
    if not bad.any():
        return z
    idx = distance_transform_edt(bad, return_distances=False, return_indices=True)
    return z[tuple(idx)]


def slope_aspect(z, res):
    gy, gx = np.gradient(z, res)  # gy: change per row (southward)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    # Downslope direction, clockwise from north.
    aspect = np.degrees(np.arctan2(gx, -gy)) % 360  # uphill direction
    aspect = (aspect + 180) % 360
    return slope.astype(np.float32), aspect.astype(np.float32)


def _win(res, metres):
    return max(3, int(round(metres / res)) | 1)


def overhead(z, res, release, recv, order):
    """D8 routing of release areas downhill.

    Returns (release cells draining through each cell, max alpha in degrees
    from a release cell above, path length in metres to that release cell).
    Each cell keeps the one upstream release candidate (top elevation, path
    length) that gives it the steepest alpha, which is greedy but close.
    """
    n = recv.size
    zf = z.ravel()
    rel = release.ravel()
    ncols = z.shape[1]
    up_rel = rel.astype(np.float64).copy()
    top = np.where(rel, zf, -np.inf)
    length = np.zeros(n)
    best = np.full(n, -1.0)  # tan(alpha) at the cell, -1 for none
    for c in order[::-1]:  # sources first
        r = recv[c]
        if r < 0:
            continue
        up_rel[r] += up_rel[c]
        if top[c] == -np.inf:
            continue
        dr, dc = divmod(int(r), ncols)
        sr, sc = divmod(int(c), ncols)
        step = res * (1.4142135 if (dr != sr and dc != sc) else 1.0)
        L = length[c] + step
        t = (top[c] - zf[r]) / L
        if t > best[r]:
            best[r] = t
            if not rel[r] or top[r] < top[c]:
                top[r], length[r] = top[c], L
    alpha = np.where(best > 0, np.degrees(np.arctan(np.maximum(best, 0))), 0.0)
    return (up_rel.reshape(z.shape), alpha.reshape(z.shape).astype(np.float32),
            np.where(best > 0, length, 0).reshape(z.shape).astype(np.float32))


def compute(dtm, dsm, res, flow=None, landcover=None, chm=None, chm_mode="add"):
    """dict of feature name -> float32 array on the grid. NaN where dtm is.

    chm: CHMv2 stats from canopy.fetch_chm, or None. chm_mode "add" keeps the
    DSM - DTM canopy and adds CHMv2 features; "replace" also takes canopy
    height, tree cover and so release areas from CHMv2 instead."""
    bad = ~np.isfinite(dtm)
    z = _fill(dtm)
    canopy = np.clip(_fill(dsm) - z, 0, 60) if dsm is not None else np.zeros_like(z)
    if chm is not None and chm_mode == "replace":
        canopy = chm["mean"]
    slope, aspect = slope_aspect(z, res)
    f = {"slope": slope,
         "aspect_n": np.cos(np.radians(aspect)).astype(np.float32),
         "aspect_e": np.sin(np.radians(aspect)).astype(np.float32)}
    zs = uniform_filter(z, 3)
    f["curvature"] = (z - zs).astype(np.float32)
    for m in (90, 210, 450, 900):
        w = _win(res, m)
        f[f"slope_mean_{m}"] = uniform_filter(slope, w).astype(np.float32)
        f[f"slope_max_{m}"] = maximum_filter(slope, w).astype(np.float32)
    # Terrain complexity: how much slope and aspect vary around the pixel.
    for m in (210, 450):
        w = _win(res, m)
        mean = uniform_filter(slope, w)
        f[f"slope_std_{m}"] = np.sqrt(np.maximum(uniform_filter(slope * slope, w) - mean * mean, 0)).astype(np.float32)
    an, ae = np.cos(np.radians(aspect)), np.sin(np.radians(aspect))
    steep = slope >= 20  # aspect means little on flat ground
    w = _win(res, 450)
    wn, we = uniform_filter(an * steep, w), uniform_filter(ae * steep, w)
    share = np.maximum(uniform_filter(steep.astype(np.float32), w), 1e-6)
    f["aspect_spread_450"] = (1 - np.hypot(wn, we) / share).astype(np.float32)
    # Drop below: cliffs and terrain traps under the pixel.
    from scipy.ndimage import minimum_filter
    for m in (210, 450):
        f[f"drop_below_{m}"] = (z - minimum_filter(z, _win(res, m))).astype(np.float32)
    for m in (150, 450, 1500):
        w = _win(res, m)
        f[f"tpi_{m}"] = (z - uniform_filter(z, w)).astype(np.float32)
    w = _win(res, 1500)
    f["relief_1500"] = (maximum_filter(z, w) - z).astype(np.float32)
    f["canopy_h"] = canopy.astype(np.float32)
    trees = (canopy >= OPEN_CANOPY_M).astype(np.float32)
    if chm is not None and chm_mode == "replace":
        trees = (chm["cover"] >= 0.5).astype(np.float32)
    if chm is not None:
        for k, v in chm.items():
            f[f"chm_{k}"] = v.astype(np.float32)
        for m in (90, 210, 450):
            f[f"chm_cover_{m}"] = uniform_filter(chm["cover"], _win(res, m)).astype(np.float32)
        f["chm_gap_210"] = uniform_filter(chm["gap"], _win(res, 210)).astype(np.float32)
    for m in (90, 210, 450, 900):
        f[f"cover_{m}"] = uniform_filter(trees, _win(res, m)).astype(np.float32)
    # Elevation above the local treeline: the 90th percentile elevation of
    # forested pixels in this grid. Treeline is ~1600-1900 m on the coast and
    # ~2000-2300 m in the Rockies, so this travels between regions better than
    # raw elevation.
    forested = f["cover_90"] > 0.5
    tl = np.percentile(z[forested], 90) if forested.sum() > 100 else np.percentile(z, 50)
    f["above_treeline"] = (z - tl).astype(np.float32)
    release = (slope >= RELEASE_MIN) & (slope <= RELEASE_MAX) & (uniform_filter(trees, 3) < 0.5)
    f["release"] = release.astype(np.float32)
    for m in (210, 450, 900, 1500):
        w = _win(res, m)
        f[f"release_frac_{m}"] = uniform_filter(release.astype(np.float32), w).astype(np.float32)
        f[f"steep35_frac_{m}"] = uniform_filter((slope >= 35).astype(np.float32), w).astype(np.float32)
    f["dist_release"] = (distance_transform_edt(~release) * res).astype(np.float32) if release.any() \
        else np.full(z.shape, 1e4, np.float32)
    if landcover is not None:
        for g, frac in landcover.items():
            f[f"lc_{g}"] = frac
            if g in ("trees", "ice", "bare"):
                for m in (210, 900):
                    f[f"lc_{g}_{m}"] = uniform_filter(frac, _win(res, m)).astype(np.float32)
        ice = landcover["ice"] >= 0.5
        f["dist_ice"] = ((distance_transform_edt(~ice) * res).astype(np.float32) if ice.any()
                         else np.full(z.shape, 1e4, np.float32))
    recv, order = flow if flow is not None else drainage.flow(z)
    up, alpha, plen = overhead(z, res, release, recv, order)
    f["release_above"] = np.log1p(up).astype(np.float32)
    f["alpha"] = alpha
    f["alpha_max_150"] = maximum_filter(alpha, _win(res, 150))
    f["alpha_max_450"] = maximum_filter(alpha, _win(res, 450))
    f["alpha_mean_450"] = uniform_filter(alpha, _win(res, 450)).astype(np.float32)
    f["release_above_max_450"] = maximum_filter(f["release_above"], _win(res, 450))
    f["path_len"] = plen
    acc = drainage.accumulation(recv, order).reshape(z.shape)
    f["flow_acc"] = np.log1p(acc).astype(np.float32)
    for k in f:
        f[k][bad] = np.nan
    return f


def names() -> list[str]:
    z = np.add.outer(np.arange(8.0), np.arange(8.0)) * 10
    return list(compute(z.astype(np.float32), z.astype(np.float32), 30.0))
