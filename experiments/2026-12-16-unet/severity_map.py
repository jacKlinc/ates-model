"""Continuous severity and confidence for one area, from its out-of-fold U-Net.

Predicts the whole raster of one area with the U-Net trained without that
area's fold (seed 0 and seed 1 averaged where both exist), then draws:
expert labels, the model's class, expected severity
(1 x p_simple + 2 x p_challenging + 3 x p_complex), and expected severity
faded where the model is unsure (1 - normalised entropy).

    ATES_DATA=... uv run --with torch --with matplotlib ... python experiments/2026-12-16-unet/severity_map.py 532 out/severity-532.png
"""
import json
import os
import pickle
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).parent))
from train import UNet, predict  # noqa: E402

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from ates_model import dataset  # noqa: E402
from ates_model.labels import load_areas  # noqa: E402

ATES = ["#2e9e3e", "#2370cd", "#191919"]  # the ATES map convention: green, blue, black
BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]  # sequential 100-700


def hillshade(z, az=315, alt=45, cell=30.0):
    gy, gx = np.gradient(np.nan_to_num(z, nan=np.nanmean(z)), cell)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    a, e = np.radians(az), np.radians(alt)
    return np.clip(np.sin(e) * np.cos(slope) + np.cos(e) * np.sin(slope) * np.cos(a - aspect), 0, 1)


def main(aid: int, out: Path):
    torch.set_num_threads(int(os.environ.get("THREADS", 2)))
    r = np.load(f"data/unet/{aid}.npz")
    X = np.load(f"data/unet/X/{aid}.npy", mmap_mode="r")
    meta = json.loads(Path("data/unet/meta.json").read_text())
    fold = int(np.bincount(pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes()).fold[r["rows"]]).argmax())
    probs = []
    for run in ("out/unet", "out/unet-s1"):
        p = Path(run) / f"fold{fold}.pt"
        if p.exists():
            m = UNet(len(meta["features"]))
            m.load_state_dict(torch.load(p))
            probs.append(predict(m, X))
    prob = np.mean(probs, 0)
    sev = (prob * np.array([1, 2, 3])[:, None, None]).sum(0)
    conf = 1 + (prob * np.log(np.clip(prob, 1e-9, 1))).sum(0) / np.log(3)

    area = next(a for a in load_areas(Path(os.environ["ATES_DATA"])) if a.id == aid)
    grid, y, feats, blocks, dtm = dataset.area_layers(area, Path("data/cache"))
    lab = np.argwhere(y > 0)
    pad = meta["pad"]
    r0, c0 = np.maximum(lab.min(0) - pad, 0)
    hs = hillshade(dtm[r0:r0 + sev.shape[0], c0:c0 + sev.shape[1]])
    yy, valid = r["y"], r["valid"]
    mask = (yy > 0) & valid

    km = sev.shape[1] * 0.03, sev.shape[0] * 0.03
    ext = (0, km[0], 0, km[1])
    asp = km[0] / km[1]
    fig, ax = plt.subplots(1, 4, figsize=(max(4 * 4.2 * asp + 0.8, 11), 6.0), constrained_layout=True)
    cls_cmap = ListedColormap(ATES)
    for a in ax:
        a.imshow(hs, cmap="gray", vmin=-0.4, vmax=1.2, extent=ext)
        a.set_xticks([]), a.set_yticks([])
        for s in a.spines.values():
            s.set_color("#cccccc")
    ax[0].imshow(np.ma.masked_where(~mask, yy - 1), cmap=cls_cmap, vmin=0, vmax=2, alpha=0.6, extent=ext, interpolation="nearest")
    ax[0].set_title("Expert labels", loc="left", fontsize=12)
    ax[1].imshow(np.ma.masked_where(~valid, prob.argmax(0)), cmap=cls_cmap, vmin=0, vmax=2, alpha=0.6, extent=ext, interpolation="nearest")
    ax[1].set_title("Model: likeliest class", loc="left", fontsize=12)
    seq = LinearSegmentedColormap.from_list("blue", BLUE)
    im = ax[2].imshow(np.ma.masked_where(~valid, sev), cmap=seq, vmin=1, vmax=3, alpha=0.85, extent=ext)
    ax[2].set_title("Model: expected severity", loc="left", fontsize=12)
    rgba = seq((np.clip(sev, 1, 3) - 1) / 2)
    rgba[..., 3] = np.where(valid, 0.15 + 0.8 * np.clip(conf, 0, 1), 0)
    ax[3].imshow(rgba, extent=ext)
    ax[3].set_title("Faded where unsure", loc="left", fontsize=12)
    for a in ax[1:]:
        a.contour(np.flipud(mask).astype(float), levels=[0.5], colors="#666666", linewidths=0.6,
                  extent=ext)
    ax[0].plot([0.3, 1.3], [0.3, 0.3], color="white", lw=3)
    ax[0].text(0.8, 0.55, "1 km", color="white", ha="center", va="bottom", fontsize=9)
    fig.legend(handles=[Patch(color=c, alpha=0.7, label=l) for c, l in zip(ATES, ["Simple", "Challenging", "Complex"])],
               loc="outside lower left", ncol=3, frameon=False, fontsize=10)
    cb = fig.colorbar(im, ax=ax[2:], orientation="horizontal", location="bottom", shrink=0.5, aspect=40)
    cb.set_ticks([1, 1.5, 2, 2.5, 3], labels=["1 Simple", "1.5", "2 Challenging", "2.5", "3 Complex"])
    cb.outline.set_visible(False)
    agree = (prob.argmax(0)[mask] == yy[mask] - 1).mean()
    fig.suptitle(f"Area {aid}, held-out fold {fold}, {len(probs)} U-Net seeds. Grey line: labelled extent.\n"
                 f"Model class matches labels on {agree:.0%} of labelled pixels.", x=0.01, ha="left", fontsize=10, color="#666666")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=130)
    # Where is the model unsure, relative to label edges?
    from scipy.ndimage import distance_transform_edt
    edge = np.zeros_like(mask)
    for k in (1, 2, 3):
        m = yy == k
        edge |= m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
    d = distance_transform_edt(~edge) * 30
    for lo, hi in ((0, 60), (60, 150), (150, 1e9)):
        s = mask & (d >= lo) & (d < hi)
        print(f"{lo}-{hi} m from a label edge: mean confidence {conf[s].mean():.2f}, mean |severity - label| {np.abs(sev[s] - yy[s]).mean():.2f}")


if __name__ == "__main__":
    main(int(sys.argv[1]), Path(sys.argv[2]))
