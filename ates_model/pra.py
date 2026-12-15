"""Potential release areas: a numpy port of AutoATES v2.0's PRA_AutoATES-v2.0.py.

Original: Copyright (C) 2022 Håvard Boutera Toft (NVE), reimplementing
Veitinger et al. (2016) and Sharp (2018). GPL-3.0, so this port is GPL-3.0.

Fuzzy membership of slope, wind shelter and forest, combined with a fuzzy
AND, thresholded and sieved. The port does the same arithmetic in the same
data types as the original, which reads the DEM back from a float32 GeoTIFF
and forest cover from an int16 one, so the outputs match it exactly (see
tests/test_pra.py). The only change is speed: wind shelter is computed for
all pixels at once instead of in a Python loop.

Quirks kept on purpose, until the tests say otherwise:
  - forest membership at or below 1e-5 becomes 1 (no forest effect);
  - wind shelter is -9999 within `radius` of the edge and where the window
    centre has no data, which drives the PRA to 0 there;
  - heights of exactly 0 count as no data in the wind shelter window;
  - 'no_forest' uses the DEM with its -9999 no-data cells as the forest layer.
"""
from __future__ import annotations

import numpy as np

NODATA = -9999

# (a, b, c) of the Cauchy membership 1 / (1 + ((x - c) / a) ** (2b)).
SLOPE = (11, 4, 43)
WINDSHELTER = (3, 10, 3)
FOREST = {"stems": (350, 2, -120), "bav": (20, 3.5, -10), "sen2cc": (50, 1.5, 0),
          "pcc": (40, 3.5, -15), "no_forest": (40, 3.5, -15)}


def cauchy(x, a, b, c):
    # Far from c the power overflows to inf and the membership is 0, as in the original.
    with np.errstate(over="ignore"):
        return 1 / (1 + ((x - c) / a) ** (2 * b))


def forest_membership(forest, forest_type):
    a, b, c = FOREST[forest_type]
    f = cauchy(forest, a, b, c)
    f[np.where(f <= 0.00001)] = 1
    return f


def _sector_mask(n, radius, angle_range):
    x, y = np.ogrid[:n, :n]
    tmin, tmax = np.deg2rad(angle_range)
    if tmax < tmin:
        tmax += 2 * np.pi
    r2 = (x - radius) * (x - radius) + (y - radius) * (y - radius)
    theta = np.arctan2(x - radius, y - radius) - tmin
    theta %= (2 * np.pi)
    return (r2 <= radius * radius) * (theta <= (tmax - tmin))


def windshelter(dem, cell, radius=2, prob=0.5, winddir=0, windtol=180):
    """Wind shelter index (radians, float32): the `prob` quantile of the angles
    up to the cells within `radius` (in the wind sector). Positive is
    sheltered. -9999 at the edges and where it cannot be computed."""
    # The original re-reads the DEM file here, without the -100 m rule: only
    # its no-data value (and 0) are left out below.
    z = _as_file(dem).astype(float)
    n = 2 * radius + 1
    xa, ya = np.mgrid[0:n, 0:n]
    dist = np.sqrt((xa - radius) ** 2 + (ya - radius) ** 2) * cell
    mask = _sector_mask(n, radius, (winddir - windtol + 270, winddir + windtol + 270))
    mask[radius, radius] = True
    rows, cols = z.shape
    h, w = rows - 2 * radius, cols - 2 * radius
    out = np.full((rows, cols), NODATA, np.float32)
    if h <= 0 or w <= 0:
        return out

    def window(i, j):
        v = z[i:i + h, j:j + w] * mask[i, j]
        return np.where((v == NODATA) | (v == 0), np.nan, v)

    centre = window(radius, radius)
    angles = []
    for i in range(n):
        for j in range(n):
            if i == radius and j == radius:
                continue
            with np.errstate(divide="ignore", invalid="ignore"):
                angles.append(np.arctan((window(i, j) - centre) / dist[i, j]))
    with np.errstate(invalid="ignore"), _quiet():
        q = np.nanquantile(np.stack(angles), prob, axis=0)
    out[radius:-radius, radius:-radius] = np.nan_to_num(q.astype(np.float32), nan=NODATA)
    return out


class _quiet:
    """nanquantile warns on all-NaN windows (no-data centres): expected here."""
    def __enter__(self):
        import warnings
        self._w = warnings.catch_warnings()
        self._w.__enter__()
        warnings.simplefilter("ignore", RuntimeWarning)

    def __exit__(self, *exc):
        return self._w.__exit__(*exc)


def _as_file(dem):
    """The DEM as written to the original's GeoTIFF: float32, -9999 for no data."""
    return np.where(np.isfinite(dem), dem, NODATA).astype(np.float32)


def _as_read(dem):
    """The DEM as the original reads it: float32, -9999 for no data and below -100."""
    z = np.where(np.isfinite(dem), dem, NODATA).astype(np.float32)
    z[np.where(z < -100)] = NODATA
    return z


def pra(dem, cell, forest=None, forest_type="no_forest", radius=2, prob=0.5, winddir=0, windtol=180,
        pra_thd=0.15, sf=3) -> dict:
    """windshelter (float32), pra_continuous (int16, 0-100) and pra_binary
    (int16, 0/1, sieved) on the DEM's grid. forest: percent canopy cover for
    'pcc', stems per hectare for 'stems'; ignored for 'no_forest'."""
    from rasterio.features import sieve

    if forest_type not in ("pcc", "stems", "no_forest"):
        # The original reads no forest layer for 'bav' and 'sen2cc' and fails.
        raise ValueError(f"forest_type {forest_type!r}: the original supports pcc, stems and no_forest")
    z = _as_read(dem)
    px, py = np.gradient(z, cell)
    slope_deg = np.degrees(np.arctan(np.sqrt(px ** 2 + py ** 2)))

    ws = windshelter(dem, cell, radius, prob, winddir, windtol)

    slopeC = cauchy(slope_deg, *_abc(SLOPE))
    windshelterC = cauchy(ws, *_abc(WINDSHELTER))
    if forest_type == "no_forest":
        f = np.where(z > -100, 0, z)
    else:
        if forest is None:
            raise ValueError(f"forest_type {forest_type!r} needs a forest layer")
        f = np.asarray(forest).astype(np.int16)
    forestC = forest_membership(f, forest_type)

    slopeC = np.round(slopeC, 5)
    windshelterC = np.round(windshelterC, 5)
    forestC = np.round(forestC, 5)
    minvar = np.minimum(np.minimum(slopeC, windshelterC), forestC)
    P = (1 - minvar) * minvar + minvar * (slopeC + windshelterC + forestC) / 3
    P = np.round(P, 5)
    P = P * 100
    continuous = P.astype("int16")

    thd = pra_thd * 100
    P[np.where((0 <= P) & (P < thd))] = 0
    P[np.where((thd < P) & (P <= 100))] = 1
    binary = P.astype("int16")
    binary = sieve(binary, size=sf + 1, connectivity=8)
    return {"windshelter": ws, "pra_continuous": continuous, "pra_binary": binary.astype(np.int16)}


def _abc(t):
    a, b, c = t
    return a, b, c
