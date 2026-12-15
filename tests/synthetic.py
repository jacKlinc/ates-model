"""Synthetic ground for the tests: terrain, elevation and land cover as
functions of the map coordinates (so neighbouring grids see the same ground),
ATES KMZs, an in-process stand-in for the process pool, and a gdalwarp
stand-in that writes the raster it was asked for. No network, no
Avalanche Canada data."""
import json
import zipfile
from concurrent.futures import Future
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from ates_model import dataset
from ates_model.grid import Grid
from ates_model.models import GBM

# ---- terrain and the fetchers it replaces --------------------------------------


def terrain(grid: Grid) -> np.ndarray:
    """Ridges and valleys, 0-60 degree slopes, as a function of UTM x, y."""
    r, c = np.mgrid[0:grid.nrows, 0:grid.ncols]
    x, y = grid.centres(r, c)
    return (2000 + 1200 * np.sin(x / 1200) * np.cos(y / 1500) + 0.04 * (x % 4000)).astype(np.float32)


def fake_mrdem(grid, kind, out):
    z = terrain(grid)
    if kind == "dsm":
        r, c = np.mgrid[0:grid.nrows, 0:grid.ncols]
        x, _ = grid.centres(r, c)
        z = z + np.where((x // 900) % 2 == 0, 20, 0).astype(np.float32)  # forest bands
    return z


def fake_landcover(grid, out):
    r, c = np.mgrid[0:grid.nrows, 0:grid.ncols]
    _, y = grid.centres(r, c)
    water = ((y // 600) % 7 == 0).astype(np.float32)  # lake strips
    zero = np.zeros(grid.shape, np.float32)
    return {"trees": zero, "open": 1 - water, "bare": zero, "ice": zero, "water": water}


# ---- synthetic areas ---------------------------------------------------------

# (id, centre lat, lon): one per report region the model splits on.
AREAS = [(1, 50.00, -123.00), (2, 50.50, -117.40), (3, 49.30, -117.90)]
FAILING_AREA = 9
HALF = 0.008  # degrees: about 1.2 km by 1.8 km per area


def kml(name, lat, lon):
    w, e, s, n = lon - HALF, lon + HALF, lat - HALF, lat + HALF
    third = (e - w) / 3

    def poly(style, x0, x1):
        ring = f"{x0},{s} {x1},{s} {x1},{n} {x0},{n} {x0},{s}"
        return (f"<Placemark><styleUrl>{style}</styleUrl><Polygon><outerBoundaryIs><LinearRing>"
                f"<coordinates>{ring}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>")

    zones = "".join(poly(st, w + i * third, w + (i + 1) * third)
                    for i, st in enumerate(("#zone_green_style", "#zone_blue_style", "#zone_black_style")))
    return (f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f"<name>{name}</name>{poly('#area_styles', w, e)}{zones}</Document></kml>")


def write_data(folder: Path, areas) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    index = []
    for aid, lat, lon in areas:
        with zipfile.ZipFile(folder / f"{aid}.kmz", "w") as z:
            z.writestr("doc.kml", kml(f"Area {aid}", lat, lon))
        index.append({"id": aid, "file": f"{aid}.kmz", "name": f"Area {aid}", "centre": [lat, lon]})
    (folder / "index.json").write_text(json.dumps(index))
    return folder


class SerialExecutor:
    """ProcessPoolExecutor stand-in: runs each job at once, in this process,
    so the fetchers patched here are the ones used."""

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def submit(self, fn, *args, **kwargs):
        f = Future()
        try:
            f.set_result(fn(*args, **kwargs))
        except Exception as e:  # noqa: BLE001 - handed to the caller through the future
            f.set_exception(e)
        return f


def failing_mrdem(g, kind, out):
    raise RuntimeError("no elevation here")


def patch_world(mp):
    def mrdem(g, kind, out):
        # The failing area is the one far to the east.
        if g.x0 > 0 and g.epsg == 32613:
            return failing_mrdem(g, kind, out)
        return fake_mrdem(g, kind, out)
    mp.setattr(dataset, "fetch_mrdem", mrdem)
    mp.setattr(dataset, "fetch_landcover", fake_landcover)
    mp.setattr(dataset, "ProcessPoolExecutor", SerialExecutor)
    mp.setattr(GBM, "params", dict(GBM.params, n_estimators=20, min_child_samples=20, n_jobs=2))


# ---- gdalwarp ----------------------------------------------------------------


def fake_gdalwarp(calls):
    """subprocess.run stand-in for gdalwarp: writes the raster asked for at the last argument."""
    def run(cmd, check, env, **kw):
        calls.append(cmd)
        x0, y1, x1, y0 = (float(v) for v in cmd[cmd.index("-te") + 1:cmd.index("-te") + 5])
        res = float(cmd[cmd.index("-tr") + 1])
        w, h = round((x1 - x0) / res), round((y0 - y1) / res)
        if "-ot" in cmd:  # elevation: a slope, with a no-data corner
            a = np.add.outer(np.arange(h), np.arange(w)).astype(np.float32)
            a[0, 0] = -32768
            dtype = "float32"
        else:  # WorldCover codes: trees on the left, water on the right
            a = np.where(np.arange(w)[None, :] < w // 2, 10, 80).repeat(h, 0).astype(np.uint8)
            dtype = "uint8"
        crs = cmd[cmd.index("-t_srs") + 1]
        with rasterio.open(cmd[-1], "w", driver="GTiff", height=h, width=w, count=1, dtype=dtype,
                           crs=crs, transform=from_origin(x0, y0, res, res)) as ds:
            ds.write(a, 1)
    return run
