"""AutoATES v2.0's release areas and Flow-Py runout, as features.

The model's own release and runout features are cheap stand-ins: open
slopes of 30-50 degrees, and alpha along the single D8 flow path below them
(features.py). This runs the real thing, with the settings AutoATES v2.0
uses (baselines/run_autoates.py):

- PRA (ates_model.pra): forest type "pcc" from percent canopy cover (share
  of the 3 x 3 neighbourhood with canopy at least 5 m), radius 2,
  probability 0.5, no wind direction, threshold 0.15, sieve 3;
- Flow-Py (the Go port in flowpy/): alpha 25, exponent 8, flux threshold
  3e-4, max energy line height 270 m, no forest friction (AutoATES passes
  zeros).

Features per pixel:
- pra_cont: continuous PRA (0-100); pra: binary release area;
- windshelter: the PRA's wind shelter index (clipped, -9999 edges as 0);
- pra_frac_{210,450,900}: share of release area around the pixel;
- fp_count: log(1 + number of release cells whose paths reach the pixel);
- fp_angle: Flow-Py travel angle (the steepest from any release above);
- fp_zdelta: energy line height above the ground (kinetic energy proxy);
- fp_flux, fp_distance: routed flux and path length to the pixel;
- fp_angle_max_{150,450}, fp_count_max_450: the same over windows.

Results are cached per area: Flow-Py over a 20 km area takes about a minute.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter, uniform_filter

from . import pra

FLOWPY_OUT = ("zdelta", "flux", "count", "fp_angle", "fp_distance")
REPO = Path(__file__).resolve().parent.parent


def flowpy_binary() -> Path:
    """The Flow-Py port's CLI, built into flowpy/bin on first use."""
    exe = REPO / "flowpy" / "bin" / "flowpy"
    if not exe.exists():
        exe.parent.mkdir(exist_ok=True)
        subprocess.run(["go", "build", "-o", str(exe), "./cmd/flowpy"], cwd=REPO / "flowpy", check=True)
    return exe


def percent_canopy_cover(canopy_h: np.ndarray) -> np.ndarray:
    """AutoATES's forest layer: 100 x share of the 3 x 3 neighbourhood with trees >= 5 m."""
    return 100 * uniform_filter((canopy_h >= 5).astype(np.float32), size=3, mode="nearest")


def run_flowpy(z: np.ndarray, release: np.ndarray, res: float, workers: int = 0) -> dict[str, np.ndarray]:
    """Flow-Py outputs for DEM z (no NaN) and boolean release, as float32 arrays."""
    rows, cols = z.shape
    with tempfile.TemporaryDirectory() as wd:
        wd = Path(wd)
        z.astype("<f4").tofile(wd / "dem.f32")
        release.astype(np.uint8).tofile(wd / "rel.u8")
        subprocess.run([str(flowpy_binary()), "-rows", str(rows), "-cols", str(cols), "-cell", repr(res),
                        "-dem", str(wd / "dem.f32"), "-release", str(wd / "rel.u8"), "-out", str(wd / "o"),
                        "-workers", str(workers)], check=True, capture_output=True)
        return {k: np.fromfile(wd / "o" / f"{k}.f32", "<f4").reshape(rows, cols) for k in FLOWPY_OUT}


def _win(res, m):
    return max(1, int(round(m / res)) | 1)


def compute(z: np.ndarray, canopy_h: np.ndarray, res: float, workers: int = 0) -> dict[str, np.ndarray]:
    """Runout features for filled DEM z and canopy height (m)."""
    p = pra.pra(z, res, percent_canopy_cover(canopy_h), forest_type="pcc", radius=2, prob=0.5,
                winddir=0, windtol=180, pra_thd=0.15, sf=3)
    release = p["pra_binary"] == 1
    f = {"pra_cont": p["pra_continuous"].astype(np.float32),
         "pra": release.astype(np.float32),
         "windshelter": np.clip(np.where(p["windshelter"] <= -9999, 0, p["windshelter"]), -50, 50).astype(np.float32)}
    for m in (210, 450, 900):
        f[f"pra_frac_{m}"] = uniform_filter(f["pra"], _win(res, m)).astype(np.float32)
    if release.any():
        fp = run_flowpy(z, release, res, workers)
    else:
        fp = {k: np.zeros(z.shape, np.float32) for k in FLOWPY_OUT}
    f["fp_count"] = np.log1p(np.maximum(fp["count"], 0)).astype(np.float32)
    f["fp_angle"] = np.nan_to_num(fp["fp_angle"]).astype(np.float32)
    f["fp_zdelta"] = np.nan_to_num(fp["zdelta"]).astype(np.float32)
    f["fp_flux"] = np.nan_to_num(fp["flux"]).astype(np.float32)
    f["fp_distance"] = np.nan_to_num(fp["fp_distance"]).astype(np.float32)
    for m in (150, 450):
        f[f"fp_angle_max_{m}"] = maximum_filter(f["fp_angle"], _win(res, m))
    f["fp_count_max_450"] = maximum_filter(f["fp_count"], _win(res, 450))
    return f


def cached(z: np.ndarray, canopy_h: np.ndarray, res: float, out: Path, workers: int = 0) -> dict[str, np.ndarray]:
    """compute(), cached at out (.npz)."""
    if out.exists():
        with np.load(out) as d:
            return {k: d[k] for k in d.files}
    f = compute(z, canopy_h, res, workers)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.npz")
    np.savez_compressed(tmp, **f)
    shutil.move(tmp, out)
    return f
