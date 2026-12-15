"""Reorder a training table's rows to match the baseline table's.

dataset.build concatenates areas in the order they finish, so two builds of
the same pixels can differ in row order. The cached folds are per row of the
baseline, so a variant must be put in the baseline's order before scoring.

    uv run python experiments/2026-12-15-canopy/align.py data/dataset-chm-add.npz
"""
import sys
from pathlib import Path

import numpy as np


def order(d):
    return np.lexsort((d["xy"][:, 1], d["xy"][:, 0], d["area"]))


def main(path: Path, base_path: Path = Path("data/dataset.npz")):
    base, d = np.load(base_path), np.load(path)
    ob, od = order(base), order(d)
    perm = np.empty(len(ob), np.int64)
    perm[ob] = od                      # row i of the baseline is row perm[i] of the variant
    out = {k: (d[k][perm] if k != "pred_xy" and len(d[k]) == len(perm) else d[k]) for k in d.files}
    for k in ("xy", "y", "area", "block", "boundary_m"):
        assert np.array_equal(out[k], base[k]), k
    np.savez_compressed(path, **out)
    print(f"{path}: aligned to {base_path}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
