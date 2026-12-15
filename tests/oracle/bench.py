"""Time the original Flow-Py and PRA against the ports on the same inputs.

    baselines/.venv/bin/python -I tests/oracle/bench.py [~/repos/ice-autoATES] [--only=pra|flowpy]

Flow-Py: every golden case, the original's calculation_effect against the Go
command (1 goroutine, then all cores), each run checked against the golden.
PRA: the original script against ates_model.pra on rough terrain up to
1000 x 1000 and the Bow Summit DEM, outputs checked equal. Prints a
markdown table. Single runs of the original (it is slow); best of 3 for the
ports. The original PRA writes GeoTIFFs as it goes and the port does not,
so its times include that I/O, as the original's do in AutoATES.
"""
from __future__ import annotations

import contextlib
import gzip
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]
import make_goldens as mg  # noqa: E402
from ates_model import pra as port  # noqa: E402


def best(fn, n=3):
    t = []
    for _ in range(n):
        s = time.perf_counter()
        out = fn()
        t.append(time.perf_counter() - s)
    return min(t), out


def fmt(s):
    return f"{s * 1000:.0f} ms" if s < 1 else f"{s:.1f} s" if s < 120 else f"{s / 60:.1f} min"


def flowpy(ice: Path, cores: int):
    fc = mg.load_flowpy(ice)
    tmp = Path(tempfile.mkdtemp())
    exe = tmp / "flowpy"
    subprocess.run(["go", "build", "-o", str(exe), "./cmd/flowpy"], cwd=ROOT / "flowpy", check=True)
    rows = []
    for d in sorted((ROOT / "flowpy" / "testdata" / "golden").iterdir()):
        m = json.loads((d / "meta.json").read_text())
        r, c, p = m["rows"], m["cols"], m["params"]
        dem = np.fromfile(d / "dem.f32", "<f4").reshape(r, c).astype(np.float64)
        rel = np.fromfile(d / "release.u8", np.uint8).reshape(r, c).astype(bool)
        forest = np.fromfile(d / "forest.f32", "<f4").reshape(r, c).astype(np.float64) if m["forest"] else None
        s = time.perf_counter()
        with contextlib.redirect_stdout(sys.stderr):  # the original prints progress
            orig = mg.run_flowpy(fc, dem, rel, forest, m["cell"], p)
        t_orig = time.perf_counter() - s
        want = np.frombuffer(gzip.decompress((d / "count.f64.gz").read_bytes()), "<f8")
        assert np.array_equal(np.asarray(orig["count"]).ravel(), want), d.name  # the original is deterministic
        args = [str(exe), "-rows", str(r), "-cols", str(c), "-cell", repr(m["cell"]), "-dem", str(d / "dem.f32"),
                "-release", str(d / "release.u8"), "-out", str(tmp / "out"), "-alpha", repr(p["alpha"]),
                "-exp", str(p["exp"]), "-flux", repr(p["flux"]), "-maxz", repr(p["maxz"])]
        if m["forest"]:
            args += ["-forest", str(d / "forest.f32")]
        times = {}
        for w in (1, cores):
            times[w], _ = best(lambda: subprocess.run(args + ["-workers", str(w)], check=True, capture_output=True))
            got = np.fromfile(tmp / "out" / "count.f32", "<f4")
            assert np.array_equal(got, want.astype(np.float32)), (d.name, w)
        rows.append((d.name, f"{r}x{c}", m["release_cells"], t_orig, times[1], times[cores]))
        print(f"flowpy {d.name}: {fmt(t_orig)} vs {fmt(times[1])}", file=sys.stderr)
    return rows


def pra(ice: Path):
    PRA = mg.load_pra(ice)
    rng = np.random.default_rng(0)
    from scipy.ndimage import gaussian_filter
    cases = []
    for n in (250, 500, 1000):
        z = gaussian_filter(rng.normal(size=(n, n)), 6) * 4000 + 1500  # rough mountains
        cases.append((f"rough {n}x{n}", z.astype(np.float32).astype(np.float64), None, 20.0, "no_forest"))
    import rasterio
    with rasterio.open(ice / mg.BOW / "dem.tif") as ds:
        z = ds.read(1).astype(np.float64)
        cell = ds.res[0]
    with rasterio.open(ice / mg.BOW / "forest.tif") as ds:
        f = ds.read(1)
    cases.append((f"Bow Summit DEM {z.shape[0]}x{z.shape[1]}, pcc", z, f, cell, "pcc"))
    rows = []
    for name, z, f, cell, ft in cases:
        p = {"forest_type": ft, "radius": 2, "prob": 0.5, "winddir": 0, "windtol": 180, "pra_thd": 0.15, "sf": 3}
        s = time.perf_counter()
        with contextlib.redirect_stdout(sys.stderr):
            orig = mg.run_pra(PRA, z, f, cell, p)
        t_orig = time.perf_counter() - s
        t_port, got = best(lambda: port.pra(z, cell, f, forest_type=ft))
        for k in ("windshelter", "pra_continuous", "pra_binary"):
            assert np.array_equal(got[k], orig[k]), (name, k)
        rows.append((name, t_orig, t_port))
        print(f"pra {name}: {fmt(t_orig)} vs {fmt(t_port)}", file=sys.stderr)
    return rows


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    only = {a[7:] for a in sys.argv[1:] if a.startswith("--only=")}
    ice = Path(args[0] if args else "~/repos/ice-autoATES").expanduser()
    cores = os.cpu_count()
    out = [f"Measured on {cores} cores. Every run's output matched the original's.", ""]
    if not only or "flowpy" in only:
        rows = flowpy(ice, cores)
        out += ["| Flow-Py case | Grid | Release cells | Original (Python) | Go, 1 core | Speed-up | "
                f"Go, {cores} cores | Speed-up |", "|---|---|---|---|---|---|---|---|"]
        for name, size, nrel, a, b, c in rows:
            out.append(f"| {name} | {size} | {nrel} | {fmt(a)} | {fmt(b)} | {a / b:.0f}x | {fmt(c)} | {a / c:.0f}x |")
        ta, tb, tc = (sum(r[i] for r in rows) for i in (3, 4, 5))
        out += [f"| **all {len(rows)}** | | | **{fmt(ta)}** | **{fmt(tb)}** | **{ta / tb:.0f}x** | "
                f"**{fmt(tc)}** | **{ta / tc:.0f}x** |", ""]
    if not only or "pra" in only:
        rows = pra(ice)
        out += ["| PRA input | Original | numpy port | Speed-up |", "|---|---|---|---|"]
        out += [f"| {n} | {fmt(a)} | {fmt(b)} | {a / b:.1f}x |" for n, a, b in rows]
    print("\n".join(out))


if __name__ == "__main__":
    main()
