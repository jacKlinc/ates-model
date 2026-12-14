"""AutoATES v2 baseline, run the way ice-autoATES runs it, on ates-model's grids.

Needs the GDAL-bindings venv in baselines/.venv and a checkout of
ice-autoATES with its autoates_v2 submodule:

    baselines/.venv/bin/python baselines/run_autoates.py ~/repos/ice-autoATES <area id>...

Reads data/cache/dtm/<id>.tif and data/cache/dsm/<id>.tif (written by
`python -m ates_model build`) and writes data/autoates/<id>.tif: ATES class
per pixel on the same grid, 0-4, or -9999.

Pipeline, as in ice-autoATES scripts/build_dataset.py:
  1. canopy height = MRDEM DSM - DTM, clipped at 0, turned into percent canopy
     cover: the share of the 3x3 neighbourhood with trees 5 m or taller. (The
     upstream PRA never reads the forest layer for forest type "bav", which
     ice-autoATES used, so "pcc" is the type that runs.)
  2. PRA (forest type "pcc", radius 2, prob 0.5, no wind direction, threshold 0.15)
  3. Flow-Py (alpha 25, exponent 8, flux threshold 3e-4, max_z 270 m)
  4. AutoATES classifier (SAT 15/18/28/39, AAT 18/24/33, CC 5/40,
     tree cover 10/50/65 %, islands under 30,000 m2 removed)
"""
import multiprocessing as mp
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import rasterio

REPO = Path(__file__).resolve().parent.parent


def write(path, arr, profile, nodata):
    p = dict(profile, driver="GTiff", dtype="float32", count=1, nodata=nodata, compress="deflate")
    with rasterio.open(path, "w", **p) as dst:
        dst.write(arr.astype("float32"), 1)


def flowpy(fp_dir, dem_path, release_path, out_dir, alpha=25, exp=8):
    sys.path.insert(0, str(fp_dir))
    import raster_io as io
    import flow_core as fc
    dem, header = io.read_raster(str(dem_path))
    release, _ = io.read_raster(str(release_path))
    forest = np.zeros_like(dem)
    procs = int(os.environ.get("AUTOATES_PROCS", mp.cpu_count()))
    release_list = fc.split_release(release, header, procs * 4)
    with mp.Pool(procs) as pool:
        results = pool.map(fc.calculation_effect,
                           [[dem, header, forest, rp, alpha, exp, 3e-4, 270] for rp in release_list])
    cell_counts = np.zeros_like(dem)
    fp_ta = np.zeros_like(dem)
    for res in results:
        cell_counts += res[2]
        fp_ta = np.maximum(fp_ta, res[5])
    out_dir.mkdir(exist_ok=True)
    io.output_raster(str(dem_path), str(out_dir / "cell_counts.tif"), cell_counts)
    io.output_raster(str(dem_path), str(out_dir / "FP_travel_angle.tif"), fp_ta)


def run(ice: Path, area_id: int) -> Path:
    out = REPO / "data" / ("autoates-noforest" if os.environ.get("NO_FOREST") else "autoates") / f"{area_id}.tif"
    if out.exists():
        return out
    sys.path.insert(0, str(ice))
    import importlib.util
    spec = importlib.util.spec_from_file_location("pra", ice / "autoates_v2" / "PRA" / "PRA_AutoATES-v2.0.py")
    pra = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pra)
    PRA = pra.PRA
    import autoates_v2.AutoATES_classifier as clf

    with rasterio.open(REPO / "data" / "cache" / "dtm" / f"{area_id}.tif") as src:
        dtm = src.read(1).astype(np.float32)
        profile = src.profile
    with rasterio.open(REPO / "data" / "cache" / "dsm" / f"{area_id}.tif") as src:
        dsm = src.read(1).astype(np.float32)
    bad = (dtm <= -32767) | ~np.isfinite(dtm)
    height = np.where(bad | (dsm <= -32767), 0, np.clip(dsm - dtm, 0, None))
    from scipy.ndimage import uniform_filter
    canopy = 100 * uniform_filter((height >= 5).astype(np.float32), size=3, mode="nearest")
    if os.environ.get("NO_FOREST"):
        canopy[:] = 0
    # Fill DEM holes from the nearest value so Flow-Py doesn't stop at them.
    if bad.any():
        from scipy.ndimage import distance_transform_edt
        idx = distance_transform_edt(bad, return_distances=False, return_indices=True)
        dtm = dtm[tuple(idx)]

    cwd = os.getcwd()
    with tempfile.TemporaryDirectory(dir=REPO / "data") as wd:
        wd = Path(wd)
        write(wd / "dem.tif", dtm, profile, -9999.0)
        write(wd / "canopy.tif", canopy, profile, -9999.0)
        os.chdir(wd)
        try:
            PRA("pcc", str(wd / "dem.tif"), str(wd / "canopy.tif"), radius=2, prob=0.5,
                winddir=0, windtol=180, pra_thd=0.15, sf=3)
            flowpy(ice / "autoates_v2" / "FlowPy_detrainment", wd / "dem.tif", wd / "PRA" / "PRA_binary.tif", wd / "res")
            clf.SZ = str(wd / "PRA" / "PRA_binary.tif")
            clf.AutoATES(str(wd), str(wd / "dem.tif"), str(wd / "canopy.tif"),
                         str(wd / "res" / "cell_counts.tif"), str(wd / "res" / "FP_travel_angle.tif"),
                         SAT01=15, SAT12=18, SAT23=28, SAT34=39, AAT1=18, AAT2=24, AAT3=33,
                         TREE1=10, TREE2=50, TREE3=65, CC1=5, CC2=40, ISL_SIZE=30000, WIN_SIZE=3)
        finally:
            os.chdir(cwd)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(wd / "ates_gen.tif", out)
        if os.environ.get("KEEP_WD"):
            shutil.copytree(wd, out.with_suffix(".wd"), dirs_exist_ok=True)
    return out


if __name__ == "__main__":
    mp.set_start_method("spawn")
    ice = Path(sys.argv[1]).expanduser()
    for a in sys.argv[2:]:
        t = time.time()
        try:
            run(ice, int(a))
            print(f"{a} done in {time.time() - t:.0f} s", flush=True)
        except Exception as e:
            print(f"{a} FAILED after {time.time() - t:.0f} s: {e!r}"[:400], flush=True)
