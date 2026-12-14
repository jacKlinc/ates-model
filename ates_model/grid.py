"""A 30 m UTM grid per area, its elevation, and the ATES zones burnt into it."""
from __future__ import annotations

import math
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import from_origin

from .labels import Area

RES = 30.0
# Room around each area for features that look beyond the pixel (runout
# from above, wind shelter), so pixels at the edge get the same inputs as
# pixels in the middle.
MARGIN_M = 2000.0
# One projection for distances between areas (BC Albers).
ALBERS = "EPSG:3005"

DEM = ("/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/"
       "Copernicus_DSM_COG_10_{0}_DEM/Copernicus_DSM_COG_10_{0}_DEM.tif")
MRDEM = "/vsicurl/https://canelevation-dem.s3.ca-central-1.amazonaws.com/mrdem-30/mrdem-30-{0}.vrt"
MRDEM_CREDIT = ("MRDEM 30 m DTM and DSM, Natural Resources Canada, Open Government Licence - Canada")
DEM_CREDIT = ("Copernicus GLO-30 DEM (c) DLR e.V. 2010-2014 and (c) Airbus Defence and "
              "Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA")


@dataclass(frozen=True)
class Grid:
    epsg: int
    x0: float  # west edge
    y0: float  # north edge
    nrows: int
    ncols: int
    res: float = RES

    @property
    def crs(self) -> str:
        return f"EPSG:{self.epsg}"

    @property
    def transform(self):
        return from_origin(self.x0, self.y0, self.res, self.res)

    @property
    def shape(self) -> tuple[int, int]:
        return self.nrows, self.ncols

    def centres(self, rows, cols) -> tuple[np.ndarray, np.ndarray]:
        """Projected x, y of pixel centres."""
        return (self.x0 + (np.asarray(cols) + 0.5) * self.res,
                self.y0 - (np.asarray(rows) + 0.5) * self.res)

    def albers(self, rows, cols) -> np.ndarray:
        """(n, 2) BC Albers coordinates of pixel centres, for distances across areas."""
        x, y = self.centres(rows, cols)
        tx = Transformer.from_crs(self.crs, ALBERS, always_xy=True)
        ax, ay = tx.transform(x, y)
        return np.column_stack([ax, ay])


def utm_epsg(lon: float, lat: float) -> int:
    zone = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zone


def grid_for(area: Area, margin_m: float = MARGIN_M, res: float = RES) -> Grid:
    w, s, e, n = area.bounds()
    epsg = utm_epsg((w + e) / 2, (s + n) / 2)
    tx = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)
    xs, ys = tx.transform([w, w, e, e], [s, n, s, n])
    x0 = math.floor((min(xs) - margin_m) / res) * res
    x1 = math.ceil((max(xs) + margin_m) / res) * res
    y0 = math.ceil((max(ys) + margin_m) / res) * res
    y1 = math.floor((min(ys) - margin_m) / res) * res
    return Grid(epsg, x0, y0, round((y0 - y1) / res), round((x1 - x0) / res), res)


def _dem_tiles(w, s, e, n) -> list[str]:
    def ns(v): return ("N" if v >= 0 else "S") + f"{abs(v):02d}"
    def ew(v): return ("E" if v >= 0 else "W") + f"{abs(v):03d}"
    return [f"{ns(a)}_00_{ew(o)}_00"
            for a in range(math.floor(s), math.ceil(n))
            for o in range(math.floor(w), math.ceil(e))]


def fetch_dem(grid: Grid, out: Path) -> np.ndarray:
    """Copernicus GLO-30 elevation on grid (float32, NaN for no data), cached at out."""
    if not out.exists():
        tx = Transformer.from_crs(grid.crs, "EPSG:4326", always_xy=True)
        x1, y1 = grid.x0 + grid.ncols * grid.res, grid.y0 - grid.nrows * grid.res
        lons, lats = tx.transform([grid.x0, grid.x0, x1, x1], [grid.y0, y1, grid.y0, y1])
        src = [DEM.format(t) for t in _dem_tiles(min(lons) - .01, min(lats) - .01, max(lons) + .01, max(lats) + .01)]
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".part.tif")
        subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", grid.crs,
                        "-te", repr(grid.x0), repr(y1), repr(x1), repr(grid.y0),
                        "-tr", repr(grid.res), repr(grid.res), "-r", "bilinear",
                        "-dstnodata", "-32768", "-ot", "Float32", "-co", "COMPRESS=DEFLATE",
                        *src, str(tmp)],
                       check=True, env={**os.environ, "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR"})
        tmp.rename(out)
    with rasterio.open(out) as ds:
        z = ds.read(1).astype(np.float32)
    if z.shape != grid.shape:
        raise ValueError(f"{out}: shape {z.shape}, want {grid.shape}")
    z[z <= -32767] = np.nan
    return z


def fetch_mrdem(grid: Grid, kind: str, out: Path) -> np.ndarray:
    """MRDEM 'dtm' (bare ground) or 'dsm' (surface, with trees) on grid, cached at out."""
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".part.tif")
        x1, y1 = grid.x0 + grid.ncols * grid.res, grid.y0 - grid.nrows * grid.res
        subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", grid.crs,
                        "-te", repr(grid.x0), repr(y1), repr(x1), repr(grid.y0),
                        "-tr", repr(grid.res), repr(grid.res), "-r", "bilinear",
                        "-srcnodata", "-32767", "-dstnodata", "-32768", "-ot", "Float32",
                        "-co", "COMPRESS=DEFLATE", MRDEM.format(kind), str(tmp)],
                       check=True, env={**os.environ, "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
                                        "GDAL_HTTP_MAX_RETRY": "5", "GDAL_HTTP_RETRY_DELAY": "2"})
        tmp.rename(out)
    with rasterio.open(out) as ds:
        z = ds.read(1).astype(np.float32)
    if z.shape != grid.shape:
        raise ValueError(f"{out}: shape {z.shape}, want {grid.shape}")
    z[z <= -32767] = np.nan
    return z


WORLDCOVER = ("/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
              "ESA_WorldCover_10m_2021_v200_{}_Map.tif")
WORLDCOVER_CREDIT = "ESA WorldCover 10 m 2021 v200, (c) ESA WorldCover project, CC BY 4.0"
# WorldCover classes grouped into what matters for avalanche terrain.
COVER_GROUPS = {"trees": (10,), "open": (20, 30, 40, 90, 95, 100), "bare": (50, 60), "ice": (70,), "water": (80,)}


def fetch_landcover(grid: Grid, out: Path) -> dict[str, np.ndarray]:
    """Share of each grid pixel in each COVER_GROUPS group, from WorldCover at
    10 m (3 x 3 subpixels per 30 m pixel), cached at out."""
    if not out.exists():
        tx = Transformer.from_crs(grid.crs, "EPSG:4326", always_xy=True)
        x1, y1 = grid.x0 + grid.ncols * grid.res, grid.y0 - grid.nrows * grid.res
        lons, lats = tx.transform([grid.x0, grid.x0, x1, x1], [grid.y0, y1, grid.y0, y1])
        s, w, n, e = min(lats) - .01, min(lons) - .01, max(lats) + .01, max(lons) + .01
        def ns(v): return ("N" if v >= 0 else "S") + f"{abs(v):02d}"
        def ew(v): return ("E" if v >= 0 else "W") + f"{abs(v):03d}"
        tiles = [ns(a) + ew(o) for a in range(math.floor(s / 3) * 3, math.floor(n / 3) * 3 + 1, 3)
                 for o in range(math.floor(w / 3) * 3, math.floor(e / 3) * 3 + 1, 3)]
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".part.tif")
        sub = grid.res / 3
        subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", grid.crs,
                        "-te", repr(grid.x0), repr(y1), repr(x1), repr(grid.y0),
                        "-tr", repr(sub), repr(sub), "-r", "near", "-dstnodata", "0",
                        "-co", "COMPRESS=DEFLATE", *[WORLDCOVER.format(t) for t in tiles], str(tmp)],
                       check=True, env={**os.environ, "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
                                        "GDAL_HTTP_MAX_RETRY": "5", "GDAL_HTTP_RETRY_DELAY": "2"})
        tmp.rename(out)
    with rasterio.open(out) as ds:
        lc = ds.read(1)
    lc = lc[:grid.nrows * 3, :grid.ncols * 3].reshape(grid.nrows, 3, grid.ncols, 3)
    return {g: np.isin(lc, codes).mean(axis=(1, 3)).astype(np.float32) for g, codes in COVER_GROUPS.items()}


def _project(rings, tx):
    out = []
    for r in rings:
        xs, ys = tx.transform([p[0] for p in r], [p[1] for p in r])
        out.append(list(zip(xs, ys)))
    return out


def burn_labels(area: Area, grid: Grid) -> np.ndarray:
    """uint8 ATES class per pixel (1-3), 0 where no zone covers the pixel centre.

    Zones are burnt in class order, so where two overlap the higher class wins.
    """
    tx = Transformer.from_crs("EPSG:4326", grid.crs, always_xy=True)
    shapes = []
    for cls, rings in sorted(area.zones, key=lambda z: z[0]):
        proj = _project(rings, tx)
        shapes.append(({"type": "Polygon", "coordinates": proj}, cls))
    if not shapes:
        return np.zeros(grid.shape, np.uint8)
    return rasterize(shapes, out_shape=grid.shape, transform=grid.transform, fill=0, dtype="uint8")
