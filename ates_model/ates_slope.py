"""Slope-distribution features from ATES v2's GIS thresholds.

ATES v2 (statham2025, Table 6, adapted from Campbell and Gould 2013) rates a
zone by the distribution of its slope angles, separately for open, gladed
and dense forest: e.g. simple open terrain has 90% of slopes at or below 20°
and 99% at or below 25°. The base features have slope means, maxima and
standard deviations; these add the distribution itself, overall and within
each forest density, and the class Table 6 implies.

Forest density comes from a canopy cover share in [0, 1]: either the share
of 30 m pixels with canopy of at least 5 m in the 3 x 3 neighbourhood, or a
numeric cover such as CHMv2's share of 5 m sub-cells with trees. (ATES
defines density by tree spacing, which a canopy model can't resolve.) With
soft=False each pixel is one class: open under 0.25, gladed 0.25 to 0.75,
dense 0.75 and over. With soft=True each pixel belongs to the classes in
proportion: open falls from 1 at no cover to 0 at 0.5, gladed peaks at 0.5,
dense rises from 0 at 0.5 to 1 at full cover; the weights sum to 1. Soft
mode also adds mean cover, and mean cover on slopes of 30° and over.
"""
import numpy as np
from scipy.ndimage import uniform_filter

WINDOWS_M = (210, 450, 900)
STEP = 2.5  # degrees between the thresholds percentiles are interpolated from
THRESHOLDS = np.arange(0, 70 + STEP, STEP)
SHARES = (20, 25, 30, 40, 45)  # "share of slope at or below"; 35 is in the base features (steep35_frac)
DENSITY = {"open": (0.0, 0.25), "gladed": (0.25, 0.75), "dense": (0.75, 1.01)}
# Table 6 as (class, condition) checks, lowest class first, per forest
# density: (quantile, max slope) pairs that must all hold.
TABLE6 = {
    "open": [(0, [(0.99, 20)]), (1, [(0.90, 20), (0.99, 25)]), (2, [(0.90, 30), (0.99, 40)])],
    "gladed": [(0, [(0.99, 25)]), (1, [(0.90, 25), (0.99, 35)]), (2, [(0.90, 35), (0.99, 45)])],
    "dense": [(0, [(0.99, 30)]), (1, [(0.99, 35)]), (2, [(0.99, 45)])],
}
# Extreme: over 45% of slopes steeper than this.
EXTREME = {"open": 35, "gladed": 45, "dense": 45}
MIN_SHARE = 0.05  # below this share of a density class in the window, its percentiles are NaN


def _win(res: float, m: float) -> int:
    return max(3, int(round(m / res)) | 1)


def density(cover: np.ndarray, soft: bool = False) -> dict[str, np.ndarray]:
    """Weight of each forest density class per pixel (0/1 unless soft)."""
    if soft:
        c = np.clip(cover, 0, 1)
        return {"open": np.clip(1 - 2 * c, 0, 1), "gladed": 1 - np.abs(2 * c - 1), "dense": np.clip(2 * c - 1, 0, 1)}
    return {k: ((cover >= lo) & (cover < hi)).astype(np.float32) for k, (lo, hi) in DENSITY.items()}


def _quantile(cum: np.ndarray, q: float) -> np.ndarray:
    """Slope at quantile q from cumulative shares cum[i] = P(slope <= THRESHOLDS[i]),
    by linear interpolation between thresholds."""
    above = cum >= q - 1e-6
    i = np.argmax(above, axis=0)  # first threshold reaching q
    i = np.where(above.any(axis=0), i, len(THRESHOLDS) - 1)
    lo = np.maximum(i - 1, 0)
    c0 = np.take_along_axis(cum, lo[None], 0)[0]
    c1 = np.take_along_axis(cum, i[None], 0)[0]
    frac = np.where(c1 > c0, (q - c0) / np.maximum(c1 - c0, 1e-9), 1.0)
    out = THRESHOLDS[lo] + np.clip(frac, 0, 1) * (THRESHOLDS[i] - THRESHOLDS[lo])
    return np.where(i == 0, 0.0, out).astype(np.float32)


def table6_class(q90: np.ndarray, q99: np.ndarray, steep_share: np.ndarray, kind: str) -> np.ndarray:
    """ATES class (0-4) Table 6 gives for one forest density, from that
    density's 90th and 99th slope percentiles and its share of slopes steeper
    than EXTREME[kind]."""
    cls = np.full(q90.shape, 3, np.float32)
    for c, conds in reversed(TABLE6[kind]):
        ok = np.ones(q90.shape, bool)
        for q, mx in conds:
            ok &= (q90 if q == 0.90 else q99) <= mx
        cls[ok] = c
    cls[steep_share > 0.45] = 4
    cls[~np.isfinite(q90)] = np.nan
    return cls


def compute(slope: np.ndarray, cover: np.ndarray, res: float, soft: bool = False) -> dict[str, np.ndarray]:
    """dict of feature name -> float32 array, from slope (degrees) and a
    canopy cover share per pixel."""
    slope = np.nan_to_num(slope, nan=0.0)
    cover = np.nan_to_num(cover, nan=0.0).astype(np.float32)
    dens = density(cover, soft)
    below = [(slope <= t).astype(np.float32) for t in THRESHOLDS]
    f = {}
    for m in WINDOWS_M:
        w = _win(res, m)
        cum = np.stack([uniform_filter(b, w) for b in below])
        f[f"slope_p90_{m}"] = _quantile(cum, 0.90)
        f[f"slope_p99_{m}"] = _quantile(cum, 0.99)
        for t in SHARES:
            f[f"slope_le{t}_{m}"] = cum[list(THRESHOLDS).index(t)].astype(np.float32)
        implied = np.zeros(slope.shape, np.float32)
        weight = np.zeros(slope.shape, np.float32)
        if soft:
            steep = (slope >= 30).astype(np.float32)
            f[f"cover_mean_{m}"] = uniform_filter(cover, w).astype(np.float32)
            ss = uniform_filter(steep, w)
            f[f"cover_steep_{m}"] = np.where(ss > 0.02, uniform_filter(cover * steep, w) / np.maximum(ss, 1e-6), np.nan).astype(np.float32)
        for kind, mask in dens.items():
            mk = mask.astype(np.float32)
            share = uniform_filter(mk, w)
            f[f"forest_{kind}_{m}"] = share.astype(np.float32)
            safe = np.maximum(share, 1e-6)
            ck = np.stack([uniform_filter(b * mk, w) for b in below]) / safe
            q90, q99 = _quantile(ck, 0.90), _quantile(ck, 0.99)
            thin = share < MIN_SHARE
            q90[thin], q99[thin] = np.nan, np.nan
            f[f"slope_p90_{kind}_{m}"] = q90
            steep = 1 - ck[list(THRESHOLDS).index(EXTREME[kind])]
            cls = table6_class(q90, q99, steep, kind)
            f[f"table6_{kind}_{m}"] = cls
            ok = np.isfinite(cls)
            implied[ok] += share[ok] * cls[ok]
            weight[ok] += share[ok]
        # Table 6 class weighted by how much of the window each density covers.
        f[f"table6_{m}"] = np.where(weight > 0, implied / np.maximum(weight, 1e-6), np.nan).astype(np.float32)
    return f
