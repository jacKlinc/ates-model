"""Maps of the areas with the most interior (>150 m from a label edge) errors.

Per area: labels, the GBM's tuned prediction, and its interior errors
coloured by direction, over slope. Uses the per-area rasters from the U-Net
experiment (data/unet) for slope and label rasters. Images show labels, so
they stay local (out/error-maps), never committed.

    uv run --with matplotlib python experiments/2026-12-16-error-analysis/error_maps.py out/canopy/baseline/oof-gbm.npz out/error-maps
"""
import json
import pickle
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from ates_model.calibrate import tuned  # noqa: E402

ATES = ListedColormap(["#2e9e3e", "#2370cd", "#191919"])


def main(gbm_path: Path, out: Path, n=8):
    out.mkdir(parents=True, exist_ok=True)
    d = np.load("data/dataset.npz")
    fold = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes()).fold
    y, area, bd = d["y"], d["area"], d["boundary_m"]
    p, _ = tuned(np.load(gbm_path)["proba"], fold, y)
    meta = json.loads(Path("data/unet/meta.json").read_text())
    si = meta["features"].index("slope")
    e = (p != y) & (bd > 150)
    ids, cnt = np.unique(area[e], return_counts=True)
    for aid in ids[np.argsort(-cnt)][:n]:
        r = np.load(f"data/unet/{aid}.npz")
        X = np.load(f"data/unet/X/{aid}.npy", mmap_mode="r")
        slope = X[si].astype(np.float32) * meta["std"][si] + meta["mean"][si]
        rows, (rr, cc) = r["rows"], r["rc"].T
        yy = r["y"]
        pred = np.zeros_like(yy)
        pred[rr, cc] = p[rows]
        # Table pixels are every second pixel: fill the gaps for display.
        from scipy.ndimage import grey_dilation
        pred = np.where(pred > 0, pred, grey_dilation(pred, size=2))
        err = np.zeros(yy.shape, np.int8)
        ie = e[rows]
        err[rr[ie], cc[ie]] = np.sign(p[rows][ie].astype(int) - y[rows][ie])
        err = np.where(err != 0, err, grey_dilation(np.abs(err), size=2) * 0 + err)
        mask = yy > 0
        h, w = yy.shape
        fig, ax = plt.subplots(1, 3, figsize=(max(3 * 4.4 * w / h + 0.6, 10), 5.2), constrained_layout=True)
        for a in ax:
            a.imshow(np.clip(slope, 0, 60), cmap="gray_r", vmin=-15, vmax=75)
            a.set_xticks([]), a.set_yticks([])
        ax[0].imshow(np.ma.masked_where(~mask, yy - 1), cmap=ATES, vmin=0, vmax=2, alpha=0.6, interpolation="nearest")
        ax[0].set_title("Labels", loc="left")
        ax[1].imshow(np.ma.masked_where(~mask | (pred == 0), pred - 1), cmap=ATES, vmin=0, vmax=2, alpha=0.6, interpolation="nearest")
        ax[1].set_title("GBM, tuned", loc="left")
        em = np.zeros((h, w, 4))
        em[err > 0] = [0.86, 0.24, 0.24, 0.9]   # rated higher than the label
        em[err < 0] = [0.95, 0.65, 0.0, 0.9]    # rated lower than the label
        ax[2].imshow(em, interpolation="nearest")
        ax[2].contour(mask.astype(float), levels=[0.5], colors="#888888", linewidths=0.5)
        ax[2].set_title("Errors over 150 m from a label edge", loc="left")
        s = area == aid
        fig.suptitle(f"Area {aid}: {(p[s] == y[s]).mean():.0%} correct, {e[s].sum():,} interior errors. Background: slope (darker is steeper).",
                     x=0.01, ha="left", fontsize=10, color="#555555")
        fig.legend(handles=[Patch(color=c, alpha=0.7, label=l) for c, l in zip(["#2e9e3e", "#2370cd", "#191919"], ["Simple", "Challenging", "Complex"])]
                   + [Patch(color="#dc3d3d", label="Model rated higher"), Patch(color="#f2a600", label="Model rated lower")],
                   loc="outside lower left", ncol=5, frameon=False)
        fig.savefig(out / f"{aid}.png", dpi=110)
        plt.close(fig)
        print(aid, int(e[s].sum()))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
