"""Test on expert ATES maps that the model never trained on.

Sykes et al. (2024), "Automated Avalanche Terrain Exposure Scale (ATES)
mapping - local validation and optimization in western Canada", NHESS 24,
947-971, published three independent expert maps and their consensus, per
pixel, for Bow Summit (Banff) and Connaught Creek (Glacier NP), on OSF
(doi:10.17605/OSF.IO/ZXJW5, GPL-3.0). Neither area has Avalanche Canada
labels within 13 km, so they are a clean test, and Bow Summit is our only
check in the Rockies.

    python -m ates_model.external out/final/model.pkl

Experts' class 0 (non-avalanche terrain) counts as simple and 4 (extreme) as
complex, as everywhere else here. "Model vs each expert" is comparable with
"expert vs the other experts": both score a map against one person's map.
"""
from __future__ import annotations

import itertools
import math
import sys
import urllib.request
import json
from pathlib import Path

import numpy as np
from pyproj import Transformer

from .evaluate import confusion, scores
from .grid import RES, Grid
from .mapping import MG
from .predict import SAFE, classes, load_model, probabilities

OSF_FOLDER = "https://api.osf.io/v2/nodes/zxjw5/files/osfstorage/6462c2259f8fa648d74dad61/"
FILES = {"Bow Summit": "BowSummit_ALOS30m_autoATES_validation.RData",
         "Connaught Creek": "Connaught_ALOS30m_autoATES_validation.RData"}
SRC_CRS = "EPSG:26911"  # NAD83 / UTM 11N, the paper's grid
UA = "route-conditions/0.1 (+https://github.com/jacKlinc/ski-conditions)"
SETTINGS = {
    "most likely class": {"weights": (1.0, 1.0), "buffer_m": 0},
    "tuned for F1 (0.8, 0.6)": {"weights": (0.8, 0.6), "buffer_m": 0},
    "weighted up (1.6, 1.8)": {"weights": SAFE["weights"], "buffer_m": 0},
    "weighted up + 60 m complex buffer (map)": SAFE,
}


def fetch(dest: Path) -> dict[str, Path]:
    dest.mkdir(parents=True, exist_ok=True)
    out = {name: dest / f for name, f in FILES.items()}
    if all(p.exists() for p in out.values()):
        return out
    req = urllib.request.Request(OSF_FOLDER, headers={"User-Agent": UA})
    listing = {f["attributes"]["name"]: f["links"]["download"] for f in json.load(urllib.request.urlopen(req))["data"]}
    for name, p in out.items():
        if not p.exists():
            req = urllib.request.Request(listing[FILES[name]], headers={"User-Agent": UA})
            p.write_bytes(urllib.request.urlopen(req).read())
    return out


def to_class(v) -> np.ndarray:
    """Expert classes 0-4 as 1-3: 0 (non-avalanche) is simple, 4 (extreme) complex."""
    v = np.asarray(v)
    return np.clip(np.where(v == 0, 1, v), 1, 3).astype(np.uint8)


def load(path: Path):
    import rdata
    df = rdata.conversion.convert(rdata.parser.parse_file(path))["ATESdf"]
    m = to_class
    return (df.x.to_numpy(), df.y.to_numpy(), m(df.ValidATES.to_numpy()),
            [m(df[f"ManualATES{i}"].to_numpy()) for i in (1, 2, 3)], m(df.AutoATES.to_numpy()))


def grid_around(x, y) -> tuple[Grid, np.ndarray, np.ndarray]:
    """A 30 m grid in WGS84 UTM 11 over the points plus margin, and each point's row, col."""
    tx = Transformer.from_crs(SRC_CRS, "EPSG:32611", always_xy=True)
    ux, uy = tx.transform(x, y)
    x0 = math.floor(ux.min() / RES) * RES - MG * RES
    y0 = math.ceil(uy.max() / RES) * RES + MG * RES
    ncols = int(math.ceil((ux.max() + MG * RES - x0) / RES)) + 1
    nrows = int(math.ceil((y0 - (uy.min() - MG * RES)) / RES)) + 1
    g = Grid(32611, x0, y0, nrows, ncols, RES)
    return g, ((y0 - uy) // RES).astype(int), ((ux - x0) // RES).astype(int)


def macro(a, b):
    return scores(confusion(a, b))["macro_f1"]


def safety(truth, pred):
    return ((pred[truth == 3] < 3).mean(), (pred[truth == 3] == 1).mean(),
            (pred[truth == 2] < 2).mean(), (pred[truth == 1] > 1).mean())


def main(argv=None):
    argv = argv or sys.argv[1:]
    model = load_model(Path(argv[0]))
    data = Path("data")
    paths = fetch(data / "external")
    lines = ["| Area | Map | Macro F1 vs consensus | Macro F1 vs each expert | Complex rated lower | Complex rated simple | Challenging rated simple | Simple rated higher |",
             "|---|---|---|---|---|---|---|---|"]
    for name, path in paths.items():
        x, y, truth, experts, auto = load(path)
        g, r, c = grid_around(x, y)
        proba, water = probabilities(g, model, data / "cache" / "external")
        pair = [macro(experts[i], experts[j]) for i, j in itertools.permutations(range(3), 2)]
        lines.append(f"| {name} | experts vs each other | | {np.mean(pair):.3f} | | | | |")
        rows = {"AutoATES v2 (tuned on these areas by the paper)": auto}
        for label, s in SETTINGS.items():
            rows[f"ours: {label}"] = classes(proba, g.res, **s)[r, c]
        for label, pred in rows.items():
            ok = pred > 0
            vs_each = np.mean([macro(e[ok], pred[ok]) for e in experts])
            u3, u31, u2, o1 = safety(truth[ok], pred[ok])
            lines.append(f"| {name} | {label} | {macro(truth[ok], pred[ok]):.3f} | {vs_each:.3f} | "
                         f"{u3:.0%} | {u31:.1%} | {u2:.0%} | {o1:.0%} |")
        print(f"{name}: {len(x):,} expert pixels, {int((rows['ours: most likely class'] == 0).sum())} off the DEM", file=sys.stderr)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
