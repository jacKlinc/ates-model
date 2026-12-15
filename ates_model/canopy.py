"""Canopy height from Meta's CHMv2 (Brandt et al. 2026), summarised per 30 m pixel.

CHMv2 is a global canopy height map at about 1 m (1.19 m Web Mercator pixels,
about 0.77 m on the ground at 50 N), in integer metres, as cloud-optimised
GeoTIFFs tiled by zoom-10 quadkey. It is read from its overview nearest
SUB_M (about 3 m on the ground here), warped onto a SUB_M sub-grid of the
area's 30 m grid, and summarised over the (30 / SUB_M)^2 sub-cells of each
pixel:

- chm_mean: mean height;
- chm_p90: 90th-percentile height;
- chm_cover: share of sub-cells at least 5 m tall (trees, as features.OPEN_CANOPY_M);
- chm_gap: share under 2 m (open ground or low shrub inside the pixel);
- chm_std: spread of heights (uneven, gappy forest vs. even stands).

No-data (water, outside the map) is 0 height. Data: CHMv2, Meta and WRI,
s3://dataforgood-fb-data/forests/v2/global/dinov3_global_chm_v2_ml3/.
"""
from __future__ import annotations

import math
import os
import subprocess
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

from .grid import Grid

CHM = ("/vsicurl/https://dataforgood-fb-data.s3.amazonaws.com/forests/v2/global/"
       "dinov3_global_chm_v2_ml3/chm/{}.tif")
CHM_CREDIT = "CHMv2 canopy height (Brandt et al. 2026), Meta and World Resources Institute"
ZOOM = 10
SUB_M = 5.0
STATS = ("mean", "p90", "cover", "gap", "std")
TREE_M, GAP_M = 5.0, 2.0


def quadkey(lon: float, lat: float, zoom: int = ZOOM) -> str:
    n = 2 ** zoom
    x = min(n - 1, int((lon + 180) / 360 * n))
    s = math.sin(math.radians(lat))
    y = min(n - 1, int((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n))
    return "".join(str(((x >> i) & 1) + 2 * ((y >> i) & 1)) for i in range(zoom - 1, -1, -1))


def tiles_for(w: float, s: float, e: float, n: float, zoom: int = ZOOM) -> list[str]:
    """Quadkeys of every tile touching the lon/lat box."""
    step = 360 / 2 ** zoom / 4  # well under a tile in both directions at these latitudes
    keys = set()
    lon = w
    while lon <= e + step:
        lat = s
        while lat <= n + step:
            keys.add(quadkey(min(lon, e), min(lat, n), zoom))
            lat += step
        lon += step
    return sorted(keys)


def summarise(h: np.ndarray, k: int) -> dict[str, np.ndarray]:
    """Per-block stats of a fine height grid h whose shape is k times the coarse grid's."""
    r, c = h.shape[0] // k, h.shape[1] // k
    b = h[:r * k, :c * k].reshape(r, k, c, k).transpose(0, 2, 1, 3).reshape(r, c, k * k)
    return {"mean": b.mean(-1), "p90": np.percentile(b, 90, axis=-1), "cover": (b >= TREE_M).mean(-1),
            "gap": (b < GAP_M).mean(-1), "std": b.std(-1)}


def fetch_chm(grid: Grid, out: Path) -> dict[str, np.ndarray]:
    """CHMv2 stats on grid (float32, one band per STATS entry), cached at out."""
    if not out.exists():
        k = round(grid.res / SUB_M)
        tx = Transformer.from_crs(grid.crs, "EPSG:4326", always_xy=True)
        x1, y1 = grid.x0 + grid.ncols * grid.res, grid.y0 - grid.nrows * grid.res
        lons, lats = tx.transform([grid.x0, grid.x0, x1, x1], [grid.y0, y1, grid.y0, y1])
        src = [CHM.format(q) for q in tiles_for(min(lons) - .01, min(lats) - .01, max(lons) + .01, max(lats) + .01)]
        out.parent.mkdir(parents=True, exist_ok=True)
        fine = out.with_suffix(".fine.tif")
        # Average within each sub-cell from the nearest overview; tiles missing from
        # the map (open water) are skipped by GDAL and left as no-data.
        subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", grid.crs,
                        "-te", repr(grid.x0), repr(y1), repr(x1), repr(grid.y0),
                        "-tr", repr(grid.res / k), repr(grid.res / k), "-r", "average",
                        "-dstnodata", "255", "-ot", "Byte", "-co", "COMPRESS=DEFLATE",
                        *src, str(fine)],
                       check=True, env={**os.environ, "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
                                        "GDAL_HTTP_MAX_RETRY": "5", "GDAL_HTTP_RETRY_DELAY": "2",
                                        "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif"})
        with rasterio.open(fine) as ds:
            h = ds.read(1).astype(np.float32)
        h[h >= 255] = 0
        stats = summarise(h, k)
        tmp = out.with_suffix(".part.tif")
        with rasterio.open(tmp, "w", driver="GTiff", height=grid.nrows, width=grid.ncols, count=len(STATS),
                           dtype="float32", crs=grid.crs, transform=grid.transform, compress="deflate") as ds:
            for i, s in enumerate(STATS, 1):
                ds.write(stats[s][:grid.nrows, :grid.ncols].astype(np.float32), i)
        tmp.rename(out)
        fine.unlink()
    with rasterio.open(out) as ds:
        a = ds.read().astype(np.float32)
    if a.shape[1:] != grid.shape:
        raise ValueError(f"{out}: shape {a.shape[1:]}, want {grid.shape}")
    return {s: a[i] for i, s in enumerate(STATS)}
