"""Differential fuzzing: random inputs through the original code and the
ports; every output must match, to the goldens' tolerances (Flow-Py 1e-9
relative, PRA wind shelter 1e-5, release areas and counts exact).

    baselines/.venv/bin/python -I tests/oracle/fuzz_diff.py [~/repos/ice-autoATES]
        [--only=pra|flowpy] [--cases=N] [--seed=S] [--jobs=J]

Terrain is drawn from several families (smooth, rough, terraced with exact
ties, cliffs, flats, no-data holes and edges), with random parameters,
release masks and forest. A case that differs is saved to
tests/oracle/fuzz-failures/ (git-ignored) with its inputs, so it can be
rerun and turned into a golden. Cases are seeded: the same --seed gives the
same cases.
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]
import make_goldens as mg  # noqa: E402

FAIL_DIR = HERE / "fuzz-failures"
OUTS = ["zdelta", "flux", "count", "zdelta_sum", "fp_angle", "fp_distance"]


def terrain(rng, rows, cols, cell):
    kind = rng.choice(["smooth", "rough", "terraced", "cliff", "flat", "plane", "spiky"])
    i = np.arange(rows, dtype=float)[:, None]
    j = np.arange(cols, dtype=float)[None, :]
    tilt = rng.uniform(0, 1.2) * cell
    base = 1000 + (rows - i) * tilt * np.cos(rng.uniform(0, 6.3)) + j * tilt * np.sin(rng.uniform(0, 6.3)) * 0.5
    if kind == "smooth":
        z = base + gaussian_filter(rng.normal(size=(rows, cols)), rng.uniform(1, 5)) * rng.uniform(50, 800)
    elif kind == "rough":
        z = base + rng.normal(size=(rows, cols)) * rng.uniform(1, 60)
    elif kind == "terraced":  # many exact ties
        z = np.round((base + gaussian_filter(rng.normal(size=(rows, cols)), 2) * 300) / rng.choice([5, 10, 50])) * 10
    elif kind == "cliff":
        z = base + np.where(i > rows * rng.uniform(0.2, 0.8), 0, rng.uniform(50, 400)) + 0 * j
    elif kind == "flat":
        z = np.full((rows, cols), 1000.0) + (rng.random((rows, cols)) < 0.1) * rng.uniform(-5, 5)
    elif kind == "plane":
        z = base + 0 * j
    else:  # spiky: isolated peaks and pits
        z = base + (rng.random((rows, cols)) < 0.05) * rng.uniform(-300, 300, (rows, cols))
    z = np.asarray(z, float)
    if rng.random() < 0.3:  # no-data holes
        z[rng.random((rows, cols)) < rng.uniform(0.01, 0.15)] = np.nan
    if rng.random() < 0.15:  # a no-data border strip
        z[:, : int(rng.integers(1, 3))] = np.nan
    return mg.f32(z), str(kind)


def flowpy_case(seed):
    rng = np.random.default_rng(seed)
    rows, cols = int(rng.integers(3, 36)), int(rng.integers(3, 36))
    cell = float(rng.choice([5.0, 10.0, 20.0, 25.7, 30.0]))
    z, kind = terrain(rng, rows, cols, cell)
    rel = (rng.random((rows, cols)) < rng.uniform(0.005, 0.2)) & np.isfinite(z)
    if rng.random() < 0.2:  # release on the edges too
        rel[0, :] |= rng.random(cols) < 0.5
        rel &= np.isfinite(z)
    forest = mg.f32(np.clip(rng.uniform(-0.2, 1.2, (rows, cols)), 0, 1)) if rng.random() < 0.4 else None
    p = {"alpha": float(rng.uniform(15, 40)), "exp": int(rng.choice([1, 2, 4, 8, 8, 8, 20, 75])),
         "flux": float(rng.choice([3e-4, 3e-4, 1e-3, 3e-3, 0.03])), "maxz": float(rng.choice([30, 100, 270, 270, 8848]))}
    return dict(seed=seed, kind=kind, dem=z, rel=rel, forest=forest, cell=cell, p=p)


def run_flowpy(args):
    seed, ice, exe = args
    c = flowpy_case(seed)
    fc = mg.load_flowpy(Path(ice))
    t = time.perf_counter()
    with contextlib.redirect_stdout(open(os.devnull, "w")):
        try:
            orig = mg.run_flowpy(fc, c["dem"], c["rel"], c["forest"], c["cell"], c["p"])
        except Exception:
            return seed, "original-error", traceback.format_exc(limit=2), 0.0
    t_orig = time.perf_counter() - t
    rows, cols = c["dem"].shape
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        c["dem"].astype("<f4").tofile(d / "dem.f32")
        c["rel"].astype(np.uint8).tofile(d / "rel.u8")
        args = [exe, "-rows", str(rows), "-cols", str(cols), "-cell", repr(c["cell"]), "-dem", str(d / "dem.f32"),
                "-release", str(d / "rel.u8"), "-out", str(d / "out"), "-f64", "-workers", str(1 + seed % 3),
                "-alpha", repr(c["p"]["alpha"]), "-exp", str(c["p"]["exp"]), "-flux", repr(c["p"]["flux"]),
                "-maxz", repr(c["p"]["maxz"])]
        if c["forest"] is not None:
            c["forest"].astype("<f4").tofile(d / "forest.f32")
            args += ["-forest", str(d / "forest.f32")]
        r = subprocess.run(args, capture_output=True, text=True)
        if r.returncode:
            return seed, "port-error", r.stderr[-500:], t_orig
        diffs = []
        for k in OUTS:
            got = np.fromfile(d / "out" / f"{k}.f64", "<f8").reshape(rows, cols)
            want = np.asarray(orig[k], float)
            # As the goldens: within 1e-9 relative. Go's maths library and
            # numpy differ in the last bits of pow and atan; counts are exact.
            tol = 0 if k == "count" else 1e-9 + 1e-9 * np.maximum(np.abs(got), np.abs(want))
            same = (got == want) | (np.abs(got - want) <= tol) | (np.isnan(got) & np.isnan(want))
            if not same.all():
                ij = np.argwhere(~same)[0]
                diffs.append(f"{k}: {int((~same).sum())} cells differ, first {tuple(ij)} got {got[tuple(ij)]!r} "
                             f"want {want[tuple(ij)]!r}")
    if diffs:
        save(f"flowpy-{seed}", c, "\n".join(diffs))
        return seed, "differs", "\n".join(diffs), t_orig
    return seed, "ok", c["kind"], t_orig


def pra_case(seed):
    rng = np.random.default_rng(seed)
    rows, cols = int(rng.integers(3, 61)), int(rng.integers(3, 61))
    cell = float(rng.choice([5.0, 10.0, 20.0, 25.7, 30.0]))
    z, kind = terrain(rng, rows, cols, cell)
    if rng.random() < 0.1:
        z = z - 1300  # parts below -100 m are no data to the original
    ft = str(rng.choice(["no_forest", "pcc", "stems"]))
    forest = None
    if ft == "pcc":
        forest = np.round(np.clip(rng.uniform(-20, 120, (rows, cols)), 0, 100))
    elif ft == "stems":
        forest = np.round(np.clip(gaussian_filter(rng.normal(size=(rows, cols)), 2) * 900 + 300, 0, 3000))
    p = {"forest_type": ft, "radius": int(rng.integers(1, 5)), "prob": float(rng.choice([0.1, 0.25, 0.5, 0.5, 0.9])),
         "winddir": int(rng.integers(0, 360)), "windtol": int(rng.choice([10, 45, 90, 180, 180])),
         "pra_thd": float(rng.choice([0.05, 0.15, 0.15, 0.3, 0.6])), "sf": int(rng.choice([0, 1, 3, 3, 10]))}
    return dict(seed=seed, kind=kind, dem=z, forest=forest, cell=cell, p=p)


def run_pra(args):
    seed, ice = args
    c = pra_case(seed)
    from ates_model import pra as port
    PRA = mg.load_pra(Path(ice))
    t = time.perf_counter()
    with contextlib.redirect_stdout(open(os.devnull, "w")), np.errstate(all="ignore"):
        try:
            orig = mg.run_pra(PRA, c["dem"], c["forest"], c["cell"], c["p"])
        except Exception:
            return seed, "original-error", traceback.format_exc(limit=2), 0.0
    t_orig = time.perf_counter() - t
    p = c["p"]
    try:
        got = port.pra(c["dem"], c["cell"], c["forest"], forest_type=p["forest_type"], radius=p["radius"],
                       prob=p["prob"], winddir=p["winddir"], windtol=p["windtol"], pra_thd=p["pra_thd"], sf=p["sf"])
    except Exception:
        save(f"pra-{seed}", c, traceback.format_exc())
        return seed, "port-error", traceback.format_exc(limit=3), t_orig
    diffs = []
    for k in ("windshelter", "pra_continuous", "pra_binary"):
        a, b = np.asarray(got[k]), np.asarray(orig[k])
        if a.shape != b.shape or a.dtype != b.dtype:
            diffs.append(f"{k}: {a.shape} {a.dtype} vs {b.shape} {b.dtype}")
            continue
        # As the goldens: wind shelter within 1e-5 (float32 quantiles), the rest exact.
        tol = 1e-5 if k == "windshelter" else 0
        same = (a == b) | (np.abs(a.astype(float) - b) <= tol) | (np.isnan(a) & np.isnan(b))
        if not same.all():
            ij = tuple(np.argwhere(~same)[0])
            diffs.append(f"{k}: {int((~same).sum())} cells differ, first {ij} got {a[ij]!r} want {b[ij]!r}")
    if diffs:
        save(f"pra-{seed}", c, "\n".join(diffs))
        return seed, "differs", "\n".join(diffs), t_orig
    return seed, "ok", c["kind"], t_orig


def save(name, c, why):
    FAIL_DIR.mkdir(exist_ok=True)
    arrays = {k: v for k, v in c.items() if isinstance(v, np.ndarray)}
    meta = {k: v for k, v in c.items() if not isinstance(v, np.ndarray) and v is not None}
    np.savez_compressed(FAIL_DIR / f"{name}.npz", meta=json.dumps(meta), why=why, **arrays)


def main():
    opts = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--"))
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ice = str(Path(args[0] if args else "~/repos/ice-autoATES").expanduser())
    n, seed0, jobs = int(opts.get("cases", 200)), int(opts.get("seed", 0)), int(opts.get("jobs", 4))
    only = opts.get("only")
    exe = str(Path(tempfile.mkdtemp()) / "flowpy")
    subprocess.run(["go", "build", "-o", exe, "./cmd/flowpy"], cwd=ROOT / "flowpy", check=True)
    bad = 0
    with ProcessPoolExecutor(jobs) as ex:
        for name, fn, work in (("flowpy", run_flowpy, [(s, ice, exe) for s in range(seed0, seed0 + n)]),
                               ("pra", run_pra, [(s, ice) for s in range(seed0, seed0 + n)])):
            if only and only != name:
                continue
            t = time.time()
            tally = {}
            for seed, status, info, _ in ex.map(fn, work):
                tally[status] = tally.get(status, 0) + 1
                if status != "ok":
                    print(f"{name} seed {seed}: {status}\n  " + info.replace("\n", "\n  "), file=sys.stderr)
                    bad += status in ("differs", "port-error")
            print(f"{name}: {n} cases in {time.time() - t:.0f} s: {tally}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
