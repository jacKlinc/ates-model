"""Label ceiling: how well do the labels agree with themselves once their edges move?

Hand-drawn zone edges are only so precise. This scores the burnt labels
against copies of themselves with the edges moved, which is roughly what a
perfect model would score against labels drawn that loosely. Two kinds of
move:

- shift: the whole label map moved d metres in one of 8 directions (an
  offset in where the polygons were drawn or registered);
- wobble: every edge moved by a smooth random displacement field with RMS
  d metres, varying over about `corr_m` (a hand that wanders along the edge).

Scores are pooled over every area and also split by distance from the
original zone edges, the same bands calibrate.by_boundary reports for the
model, so the two can be compared directly.

    ATES_DATA=path/to/ates uv run python -m ates_model.ceiling
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates

from .evaluate import confusion, scores
from .grid import burn_labels, grid_for
from .labels import load_areas

BANDS = [(0, 60), (60, 150), (150, np.inf)]
DIRECTIONS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def edge_distance(y: np.ndarray, res: float) -> np.ndarray:
    """Metres from each labelled pixel to the nearest pixel of another class."""
    bd = np.full(y.shape, np.inf, np.float32)
    for c in (1, 2, 3):
        other = (y > 0) & (y != c)
        if other.any():
            bd = np.where(y == c, np.minimum(bd, distance_transform_edt(~other) * res), bd)
    return bd


def shifted(y: np.ndarray, dr: int, dc: int) -> np.ndarray:
    """y moved dr rows and dc columns; pixels moved in from outside are 0."""
    out = np.zeros_like(y)
    r0, r1 = max(dr, 0), y.shape[0] + min(dr, 0)
    c0, c1 = max(dc, 0), y.shape[1] + min(dc, 0)
    out[r0:r1, c0:c1] = y[r0 - dr:r1 - dr, c0 - dc:c1 - dc]
    return out


def wobbled(y: np.ndarray, rms_px: float, corr_px: float, rng) -> np.ndarray:
    """y resampled through a smooth random displacement field of RMS rms_px pixels."""
    rows, cols = np.mgrid[0:y.shape[0], 0:y.shape[1]].astype(np.float32)
    field = []
    for _ in range(2):
        f = gaussian_filter(rng.standard_normal(y.shape).astype(np.float32), corr_px)
        f *= rms_px / np.sqrt(2) / (f.std() + 1e-12)  # RMS of the 2-D displacement is rms_px
        field.append(f)
    return map_coordinates(y, [rows + field[0], cols + field[1]], order=0, mode="constant", cval=0)


def area_confusions(area, shifts_m, wobbles_m, corr_m, seeds, stride):
    """{(kind, d, band): 3x3 confusion} for one area."""
    grid = grid_for(area)
    y = burn_labels(area, grid)
    bd = edge_distance(y, grid.res)
    sub = np.zeros(y.shape, bool)
    sub[::stride, ::stride] = True
    masks = {b: sub & (y > 0) & (bd >= lo) & (bd < hi) for b, (lo, hi) in enumerate(BANDS)}
    masks["all"] = sub & (y > 0)
    out = {}

    def add(kind, d, moved):
        for b, m in masks.items():
            key = (kind, d, b)
            out[key] = out.get(key, 0) + confusion(y[m], moved[m])

    for d in shifts_m:
        px = round(d / grid.res)
        for dr, dc in DIRECTIONS:
            # Diagonals move px pixels along each axis, so scale to keep d metres.
            k = px if dr == 0 or dc == 0 else max(1, round(px / np.sqrt(2)))
            add("shift", d, shifted(y, dr * k, dc * k))
    for d in wobbles_m:
        for s in seeds:
            rng = np.random.default_rng([area.id, s, int(d)])
            add("wobble", d, wobbled(y, d / grid.res, corr_m / grid.res, rng))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=os.environ.get("ATES_DATA"))
    ap.add_argument("--shifts", type=float, nargs="*", default=[30, 60, 90])
    ap.add_argument("--wobbles", type=float, nargs="*", default=[15, 30, 45, 60, 90])
    ap.add_argument("--corr", type=float, default=300.0, help="metres over which a wobble varies")
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--stride", type=int, default=2)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", type=Path, default=Path("out/ceiling.json"))
    a = ap.parse_args(argv)
    if a.data is None:
        sys.exit("set ATES_DATA or pass --data")
    areas = load_areas(a.data)
    total = {}
    with ProcessPoolExecutor(a.workers) as ex:
        futs = [ex.submit(area_confusions, ar, a.shifts, a.wobbles, a.corr, range(a.seeds), a.stride)
                for ar in areas]
        for i, f in enumerate(futs, 1):
            for k, m in f.result().items():
                total[k] = total.get(k, 0) + m
            if i % 25 == 0:
                print(f"  {i}/{len(areas)} areas", file=sys.stderr)

    rows = []
    for kind, ds in (("shift", a.shifts), ("wobble", a.wobbles)):
        for d in ds:
            r = {"kind": kind, "d_m": d, "all": scores(total[(kind, d, "all")])["macro_f1"]}
            for b in range(len(BANDS)):
                r[f"band{b}"] = scores(total[(kind, d, b)])["macro_f1"]
            r["share_band0"] = total[(kind, d, 0)].sum() / total[(kind, d, "all")].sum()
            rows.append(r)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"corr_m": a.corr, "areas": len(areas), "rows": rows}, indent=1))
    print("| Move | d | Macro F1 | 0-60 m | 60-150 m | >150 m |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['kind']} | {r['d_m']:.0f} m | {r['all']:.3f} | {r['band0']:.3f} | {r['band1']:.3f} | {r['band2']:.3f} |")


if __name__ == "__main__":
    main()
