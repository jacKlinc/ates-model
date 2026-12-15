"""Golden outputs from the ORIGINAL Flow-Py and PRA, for testing the ports.

Runs the unmodified code from the AutoATES v2.0 checkout in ice-autoATES
(autoates_v2/FlowPy_detrainment and autoates_v2/PRA) on small fixtures and
writes what they return:

    flowpy/testdata/golden/<case>/  meta.json, dem.f32 (NaN = no data),
                                 release.u8, [forest.f32], <output>.f64.gz
    tests/golden/pra/<case>.npz  inputs, parameters and outputs

Run with the baselines venv (GDAL, rasterio), from the repo root:

    baselines/.venv/bin/python -I tests/oracle/make_goldens.py [~/repos/ice-autoATES] [--only=pra|flowpy]

The fixtures are small so the original (slow) code finishes in minutes.
Every fixture is deterministic: rerunning gives identical files.
"""
from __future__ import annotations

import gzip
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tests" / "golden"
NODATA = -9999.0
FLOWPY_OUTPUTS = ["zdelta", "flux", "count", "zdelta_sum", "backcalc", "fp_angle", "fp_distance"]
BOW = "autoates_v2/test-data/Bow Summit"


# ---------- terrain ----------

def slope_runout(rows=60, cols=30, cell=10.0, deg=32.0, break_row=30):
    """Steep slope down to break_row, then flat: flow must stop on the flat."""
    i = np.arange(rows, dtype=float)[:, None]
    drop = np.where(i < break_row, (break_row - i) * cell * np.tan(np.radians(deg)), 0.0)
    return np.broadcast_to(1000 + drop, (rows, cols)).copy()


def parabola_channel(rows=70, cols=40, cell=10.0):
    """Flow-Py's test shape: parabolic profile with a Gaussian channel."""
    x = np.arange(rows, dtype=float)[:, None] * cell
    L = rows * cell
    prof = 0.4 * L * (1 - x / L) ** 2
    y = (np.arange(cols, dtype=float)[None, :] - cols / 2) * cell
    channel = -25 * np.exp(-(y ** 2) / (2 * (4 * cell) ** 2)) * np.clip(1 - x / (0.8 * L), 0, 1)
    return 1000 + prof + channel


def cone(n=51, cell=10.0, deg=35.0):
    i, j = np.mgrid[:n, :n].astype(float)
    r = np.hypot(i - n // 2, j - n // 2) * cell
    return 1000 + np.maximum(0, (n // 2) * cell - r) * np.tan(np.radians(deg))


def bowl(n=51, cell=10.0):
    i, j = np.mgrid[:n, :n].astype(float)
    r = np.hypot(i - n // 2, j - n // 2) * cell
    return 1000 + 0.004 * r ** 2


def rough(rows=50, cols=50, cell=20.0, seed=1):
    rng = np.random.default_rng(seed)
    z = gaussian_filter(rng.normal(size=(rows, cols)), 3) * 400
    i = np.arange(rows, dtype=float)[:, None]
    return 1500 + z + (rows - i) * cell * 0.45


def v_valley(rows=50, cols=31, cell=10.0):
    """Mirror-symmetric about the centre column: ties in z_delta and flux."""
    i = np.arange(rows, dtype=float)[:, None]
    j = np.abs(np.arange(cols, dtype=float)[None, :] - cols // 2)
    return 1000 + (rows - i) * cell * 0.5 + j * cell * 0.6


def slope_deg(z, cell):
    gy, gx = np.gradient(z, cell)
    return np.degrees(np.arctan(np.hypot(gx, gy)))


def bow_crop(ice: Path, size=70):
    with rasterio.open(ice / BOW / "dem.tif") as s:
        dem = s.read(1).astype(float)
        cell = s.res[0]
    with rasterio.open(ice / BOW / "pra_binary.tif") as s:
        rel = s.read(1)
    with rasterio.open(ice / BOW / "forest.tif") as s:
        forest = s.read(1).astype(float)
    r0, c0 = 90, 70
    sl = np.s_[r0:r0 + size, c0:c0 + size]
    d = dem[sl].copy()
    d[d <= -100] = np.nan
    return d, (rel[sl] == 1), forest[sl], cell


# ---------- Flow-Py ----------

def load_flowpy(ice: Path):
    sys.path.insert(0, str(ice / "autoates_v2" / "FlowPy_detrainment"))
    import flow_core  # noqa: E402  (the original module)
    return flow_core


def f32(a):
    """Inputs are stored as float32, so the original must see the same values."""
    return None if a is None else np.asarray(a, np.float32).astype(np.float64)


def run_flowpy(fc, dem, release, forest, cell, p):
    """The original calculation_effect, as AutoATES calls it."""
    dem, forest = f32(dem), f32(forest)
    d = np.where(np.isfinite(dem), dem, NODATA).astype(np.float64)
    rel = release.astype(np.float64)
    fo = np.zeros_like(d) if forest is None else forest.astype(np.float64)
    header = {"cellsize": cell, "noDataValue": NODATA}
    out = fc.calculation_effect([d, header, fo, rel, p["alpha"], p["exp"], p["flux"], p["maxz"]])
    return dict(zip(FLOWPY_OUTPUTS, out))


def write_flowpy_case(name, dem, release, forest, cell, p, res):
    d = ROOT / "flowpy" / "testdata" / "golden" / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    rows, cols = dem.shape
    meta = {"rows": rows, "cols": cols, "cell": cell, "params": p, "forest": forest is not None,
            "release_cells": int(release.sum())}
    (d / "meta.json").write_text(json.dumps(meta, indent=1))
    dem.astype("<f4").tofile(d / "dem.f32")
    release.astype(np.uint8).tofile(d / "release.u8")
    if forest is not None:
        forest.astype("<f4").tofile(d / "forest.f32")
    for k in FLOWPY_OUTPUTS:
        if k == "backcalc":
            continue  # always zero without infrastructure
        with open(d / f"{k}.f64.gz", "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
            f.write(np.asarray(res[k], dtype="<f8").tobytes())


def flowpy_cases(ice: Path):
    A = {"alpha": 25.0, "exp": 8, "flux": 3e-4, "maxz": 270.0}
    cases = []
    z = slope_runout()
    rel = np.zeros(z.shape, bool); rel[3:6, 10:20] = True
    cases.append(("slope_runout", z, rel, None, 10.0, A))
    for name, ch in [("alpha20", {"alpha": 20.0}), ("alpha32", {"alpha": 32.0}), ("exp1", {"exp": 1}),
                     ("exp75", {"exp": 75}), ("flux3e-3", {"flux": 3e-3}), ("maxz30", {"maxz": 30.0})]:
        cases.append((f"slope_runout_{name}", z, rel, None, 10.0, {**A, **ch}))
    fo = np.zeros(z.shape); fo[28:45, :] = 0.8
    cases.append(("slope_runout_forest", z, rel, fo, 10.0, A))
    single = np.zeros(z.shape, bool); single[4, 15] = True
    cases.append(("single_release", z, single, None, 10.0, A))

    # A release whose flow splits into four exactly equal shares of 0.25
    # (only the four straight neighbours are lower), with the flux threshold
    # at exactly that share and at half of it: tests < against <= at the
    # threshold, which no fuzzed input hits. Found by mutation testing.
    i, j = np.mgrid[-7:8, -7:8]
    z = 1000 - 15.0 * np.maximum(abs(i), abs(j)) + 40.0 * ((abs(i) == abs(j)) & (i != 0))
    centre = np.zeros(z.shape, bool); centre[7, 7] = True
    cases.append(("threshold_tie", z, centre, None, 10.0, {**A, "flux": 0.25}))
    cases.append(("threshold_tie_half", z, centre, None, 10.0, {**A, "flux": 0.125}))

    z = parabola_channel()
    rel = np.zeros(z.shape, bool); rel[2:5, 12:28] = True
    cases.append(("parabola_channel", z, rel, None, 10.0, A))

    z = cone()
    rel = (slope_deg(z, 10.0) > 30) & (np.hypot(*(np.mgrid[:51, :51] - 25)) < 8)
    cases.append(("cone", z, rel, None, 10.0, A))

    z = bowl()
    rr = np.hypot(*(np.mgrid[:51, :51] - 25.0))
    rel = (rr > 20) & (rr < 22)
    cases.append(("bowl", z, rel, None, 10.0, A))

    z = np.full((30, 30), 1000.0)
    rel = np.zeros(z.shape, bool); rel[14:16, 14:16] = True
    cases.append(("flat", z, rel, None, 10.0, A))

    z = slope_runout()
    z[38:40, :] += 8  # a dam across the runout
    rel = np.zeros(z.shape, bool); rel[3:6, 10:20] = True
    cases.append(("dam", z, rel, None, 10.0, A))

    z = slope_runout()
    z[20:26, 12:17] = np.nan  # no data in the path
    z[0, 0] = np.nan
    cases.append(("nodata_hole", z, rel, None, 10.0, A))

    z = slope_runout()
    edge = np.zeros(z.shape, bool); edge[0, 5:25] = True; edge[1:6, 0] = True; edge[1:6, -1] = True; edge[2:4, 1] = True
    cases.append(("edge_release", z, edge, None, 10.0, A))

    z = v_valley()
    rel = np.zeros(z.shape, bool); rel[2:4, 5:26] = True
    cases.append(("v_valley_ties", z, rel, None, 10.0, A))

    z = rough()
    s = slope_deg(z, 20.0)
    rel = (s > 30) & (s < 50)
    rel[:, :] &= np.add.outer(np.arange(50), np.arange(50)) % 3 == 0  # thin it out
    cases.append(("rough", z, rel, None, 20.0, A))
    fo = np.clip(gaussian_filter(np.random.default_rng(2).normal(size=z.shape), 4) * 3 + 0.4, 0, 1)
    cases.append(("rough_forest", z, rel, fo, 20.0, A))
    cases.append(("rough_exp1_alpha20", z, rel, None, 20.0, {**A, "exp": 1, "alpha": 20.0}))

    dem, rel, forest, cell = bow_crop(ice)
    cases.append(("bow_summit", dem, rel, None, cell, A))
    cases.append(("bow_summit_forest", dem, rel, np.clip(forest, 0, None) / 100.0, cell, A))
    return cases


# ---------- PRA ----------

def load_pra(ice: Path):
    spec = importlib.util.spec_from_file_location("pra_original", ice / "autoates_v2" / "PRA" / "PRA_AutoATES-v2.0.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.PRA


def run_pra(PRA, dem, forest, cell, p):
    """The original PRA: it reads GeoTIFFs and writes PRA/*.tif in the cwd."""
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            prof = dict(driver="GTiff", height=dem.shape[0], width=dem.shape[1], count=1,
                        crs="EPSG:32611", transform=from_origin(500000, 5700000, cell, cell))
            with rasterio.open("dem.tif", "w", dtype="float32", nodata=NODATA, **prof) as dst:
                dst.write(np.where(np.isfinite(dem), dem, NODATA).astype(np.float32), 1)
            fpath = "forest.tif"
            if forest is not None:
                with rasterio.open(fpath, "w", dtype="int16", nodata=0, **prof) as dst:
                    dst.write(forest.astype(np.int16), 1)
            PRA(p["forest_type"], "dem.tif", fpath if forest is not None else "dem.tif", p["radius"], p["prob"],
                p["winddir"], p["windtol"], p["pra_thd"], p["sf"])
            out = {}
            for k, f in [("windshelter", "windshelter.tif"), ("pra_continuous", "PRA_continous.tif"),
                         ("pra_binary", "PRA_binary.tif")]:
                with rasterio.open(Path("PRA") / f) as s:
                    out[k] = s.read(1)
        finally:
            os.chdir(here)
    return out


def thd_equal_to_a_cell(z, cell, p):
    """A pra_thd equal to some cell's rounded fuzzy value, so thd == P there.
    Uses the port's memberships, which equal the original's; the golden's
    pra_binary shows the cells left at their value."""
    sys.path.insert(0, str(ROOT))
    from ates_model import pra as port
    zr = port._as_read(z)
    gy, gx = np.gradient(zr, cell)
    s = port.cauchy(np.degrees(np.arctan(np.sqrt(gx ** 2 + gy ** 2))), *port._abc(port.SLOPE))
    ws = port.cauchy(port.windshelter(z, cell, p["radius"], p["prob"], p["winddir"], p["windtol"]), *port._abc(port.WINDSHELTER))
    f = port.forest_membership(np.where(zr > -100, 0, zr), "no_forest")
    s, ws, f = np.round(s, 5), np.round(ws, 5), np.round(f, 5)
    m = np.minimum(np.minimum(s, ws), f)
    P = np.round((1 - m) * m + m * (s + ws + f) / 3, 5)
    vals, counts = np.unique(P[(P > 0.1) & (P < 0.9)], return_counts=True)
    return float(vals[np.argmax(counts)])  # the most common, so several cells tie


def pra_cases(ice: Path):
    P = {"forest_type": "pcc", "radius": 2, "prob": 0.5, "winddir": 0, "windtol": 180, "pra_thd": 0.15, "sf": 3}
    N = {**P, "forest_type": "no_forest"}
    cases = []
    # Bands of increasing slope across the Cauchy slope curve (peak at 43 deg).
    rows, cols, cell = 40, 72, 10.0
    j = np.arange(cols)
    deg = np.repeat([15, 25, 30, 35, 40, 43, 48, 55, 65], 8)[:cols]
    step = cell * np.tan(np.radians(deg))
    prof = np.concatenate([[0], np.cumsum(step[:-1])])
    z = 1000 + np.broadcast_to(prof[None, :], (rows, cols)).copy()
    cases.append(("slope_bands", z, None, 10.0, N))
    # Ridge and pit: wind shelter at both extremes.
    i, jj = np.mgrid[:41, :41].astype(float)
    ridge = 1000 + 300 * np.exp(-((jj - 20) ** 2) / 30) + (40 - i) * 4
    cases.append(("ridge", ridge, None, 10.0, N))
    pit = 1000 - 200 * np.exp(-((i - 20) ** 2 + (jj - 20) ** 2) / 40) + i * 3
    cases.append(("pit", pit, None, 10.0, N))
    z = rough(50, 50, 20.0, seed=3)
    cases.append(("rough", z, None, 20.0, N))
    cover = np.clip(gaussian_filter(np.random.default_rng(4).normal(size=z.shape), 3) * 160 + 40, 0, 100).round()
    cases.append(("rough_pcc", z, cover, 20.0, P))
    cases.append(("rough_radius3_prob03", z, None, 20.0, {**N, "radius": 3, "prob": 0.3}))
    cases.append(("rough_wind_w45", z, None, 20.0, {**N, "winddir": 270, "windtol": 45}))
    # Sectors on each side of north, where the sector's angles pass 360.
    cases.append(("rough_wind_n30", z, None, 20.0, {**N, "winddir": 0, "windtol": 30}))
    # Ground below -100 m: no data for slope, but the original's wind shelter
    # still uses it (it re-reads the DEM without that rule). Found by fuzzing.
    cases.append(("below_minus100", z - np.quantile(z, 0.3) - 100, None, 20.0, N))  # 30% below
    # Exact boundaries the fuzzer can't hit, found by mutation testing:
    # ground at exactly -100 m (kept by the original, both for slope and the
    # no_forest layer) and just either side of it,
    # on a steep plane (so the no_forest layer, not slope, decides the
    # result there): row 20 is exactly -100 m, offset by -0.5 and +0.5 m in
    # two bands of columns.
    r_ = np.arange(40, dtype=float)[:, None]
    off = np.where(np.arange(36) < 12, 0.0, np.where(np.arange(36) < 24, -0.5, 0.5))[None, :]
    cases.append(("at_minus100", -100.0 + 15.0 * (20 - r_) + off, None, 20.0, N))
    # a zero wind tolerance, a half-circle sector whose edges fall on grid
    # directions, and a radius-4 sector with cells 0.43 deg inside one edge
    # and 0.69 deg outside the other,
    cases.append(("rough_wind_tol0", z, None, 20.0, {**N, "winddir": 0, "windtol": 0}))
    cases.append(("rough_wind_tol90", z, None, 20.0, {**N, "winddir": 0, "windtol": 90}))
    cases.append(("rough_wind_edge_r4", z, None, 20.0, {**N, "radius": 4, "winddir": 3, "windtol": 30}))
    # a threshold equal to a cell's value (the original leaves such cells at
    # their value, neither 0 nor 1),
    cases.append(("thd_equal", z, None, 20.0, {**N, "sf": 0, "pra_thd": thd_equal_to_a_cell(z, 20.0, N)}))  # sf 0: the sieve would hide them
    # and a DEM one wind window high: one row of results.
    cases.append(("narrow_5x12", z[:5, :12], None, 20.0, N))
    cases.append(("rough_wind_ne60", z, None, 20.0, {**N, "winddir": 45, "windtol": 60}))
    cases.append(("rough_wind_se10", z, None, 20.0, {**N, "winddir": 135, "windtol": 10}))
    cases.append(("rough_thd03_sf0", z, None, 20.0, {**N, "pra_thd": 0.3, "sf": 0}))
    cases.append(("rough_sf10", z, None, 20.0, {**N, "sf": 10}))
    stems = np.clip(gaussian_filter(np.random.default_rng(5).normal(size=z.shape), 3) * 900 + 200, 0, 3000).round()
    cases.append(("rough_stems", z, stems, 20.0, {**P, "forest_type": "stems"}))
    # Small steep bumps on a gentle slope: release islands for the sieve.
    i, jj = np.mgrid[:50, :50].astype(float)
    z = 1000 + (50 - i) * 2.0
    for (a, b, h) in [(10, 10, 12), (10, 30, 25), (30, 15, 40), (35, 38, 60)]:
        z += h * np.exp(-((i - a) ** 2 + (jj - b) ** 2) / 3)
    cases.append(("islands", z, None, 10.0, N))
    z2 = z.copy(); z2[20:24, 5:9] = np.nan; z2[0, :3] = np.nan
    cases.append(("nodata", z2, None, 10.0, N))
    dem, _, forest, cell = bow_crop(ice)
    cases.append(("bow_summit_pcc", dem, np.clip(forest, 0, None), cell, P))
    return cases


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    only = {a[7:] for a in sys.argv[1:] if a.startswith("--only=")}  # --only=pra or --only=flowpy
    ice = Path(args[0] if args else "~/repos/ice-autoATES").expanduser()
    fc = load_flowpy(ice)
    for name, dem, rel, forest, cell, p in (flowpy_cases(ice) if not only or "flowpy" in only else []):
        dem, forest = f32(dem), f32(forest)
        res = run_flowpy(fc, dem, rel, forest, cell, p)
        write_flowpy_case(name, dem, rel, forest, cell, p, res)
        print(f"flowpy {name}: {int(rel.sum())} release cells, {int(np.sum(res['count']))} visits", file=sys.stderr)
    if only and "pra" not in only:
        return
    PRA = load_pra(ice)
    (OUT / "pra").mkdir(parents=True, exist_ok=True)
    for name, dem, forest, cell, p in pra_cases(ice):
        out = run_pra(PRA, dem, forest, cell, p)
        np.savez_compressed(OUT / "pra" / f"{name}.npz", dem=dem, forest=forest if forest is not None else np.zeros(0),
                            cell=cell, params=json.dumps(p), **out)
        print(f"pra {name}: {int((out['pra_binary'] == 1).sum())} release cells", file=sys.stderr)


if __name__ == "__main__":
    main()
