"""Train a small U-Net on one kNNDM fold and predict that fold's test pixels.

Inputs are the 57 baseline features as rasters (rasters.py). A labelled
pixel is a training pixel for fold k only if its nearest table pixel is in
fold k's buffered training set (folds.Folds.splits, 1 km buffer), so the
U-Net trains on exactly the ground the GBM trains on. The loss is
class-weighted cross-entropy over those pixels; everything else in a patch
is context only. No flips or rotations: the aspect features encode compass
direction.

Writes out/unet/fold{k}.npz: class probabilities for fold k's test rows of
data/dataset.npz.

    uv run --with torch --index https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match \
        python experiments/2026-12-16-unet/train.py 0
"""
import argparse
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import torch
from scipy.spatial import cKDTree
from torch import nn

RASTERS = Path("data/unet")


def block(cin, cout):
    return nn.Sequential(nn.Conv2d(cin, cout, 3, padding=1), nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
                         nn.Conv2d(cout, cout, 3, padding=1), nn.BatchNorm2d(cout), nn.ReLU(inplace=True))


class UNet(nn.Module):
    """Three down, three up; receptive field about 90 pixels (2.7 km)."""

    def __init__(self, cin, w=24, classes=3):
        super().__init__()
        self.e1, self.e2, self.e3 = block(cin, w), block(w, 2 * w), block(2 * w, 4 * w)
        self.mid = block(4 * w, 8 * w)
        self.u3, self.d3 = nn.ConvTranspose2d(8 * w, 4 * w, 2, 2), block(8 * w, 4 * w)
        self.u2, self.d2 = nn.ConvTranspose2d(4 * w, 2 * w, 2, 2), block(4 * w, 2 * w)
        self.u1, self.d1 = nn.ConvTranspose2d(2 * w, w, 2, 2), block(2 * w, w)
        self.out = nn.Conv2d(w, classes, 1)
        self.pool = nn.MaxPool2d(2)

    def forward(self, x):
        e1 = self.e1(x)
        e2 = self.e2(self.pool(e1))
        e3 = self.e3(self.pool(e2))
        m = self.mid(self.pool(e3))
        d3 = self.d3(torch.cat([self.u3(m), e3], 1))
        d2 = self.d2(torch.cat([self.u2(d3), e2], 1))
        d1 = self.d1(torch.cat([self.u1(d2), e1], 1))
        return self.out(d1)


def load_areas():
    """{area id: dict(X memmap (C,H,W) float16, y, nearest table row per labelled pixel, rows, rc)}."""
    xdir = RASTERS / "X"
    xdir.mkdir(exist_ok=True)
    areas = {}
    for p in sorted(RASTERS.glob("[0-9]*.npz")):
        aid = int(p.stem)
        a = np.load(p)
        xp = xdir / f"{aid}.npy"
        if not xp.exists():
            np.save(xp, a["X"])
        near = np.full(a["y"].shape, -1, np.int64)
        lab = np.argwhere(a["y"] > 0)
        _, i = cKDTree(a["rc"]).query(lab)
        near[lab[:, 0], lab[:, 1]] = a["rows"][i]
        areas[aid] = {"X": np.load(xp, mmap_mode="r"), "y": a["y"].astype(np.int64), "near": near,
                      "rows": a["rows"], "rc": a["rc"]}
    return areas


def crop(arr, r, c, size, fill):
    """size x size window with top-left (r, c) of the last two axes, filled outside."""
    h, w = arr.shape[-2:]
    out = np.full(arr.shape[:-2] + (size, size), fill, arr.dtype)
    r0, c0, r1, c1 = max(r, 0), max(c, 0), min(r + size, h), min(c + size, w)
    if r1 > r0 and c1 > c0:
        out[..., r0 - r:r1 - r, c0 - c:c1 - c] = arr[..., r0:r1, c0:c1]
    return out


def predict(model, X, tile=256, overlap=32):
    """Class probabilities (3, H, W) for a whole area, by overlapping tiles."""
    h, w = X.shape[1:]
    prob = np.zeros((3, h, w), np.float32)
    n = np.zeros((h, w), np.float32)
    step = tile - 2 * overlap
    model.eval()
    with torch.no_grad():
        for r in range(-overlap, h, step):
            for c in range(-overlap, w, step):
                x = torch.from_numpy(crop(np.asarray(X), r, c, tile, 0).astype(np.float32))[None]
                p = torch.softmax(model(x), 1)[0].numpy()
                # Keep the tile's centre, which saw full context.
                rr0, cc0 = max(r + overlap, 0), max(c + overlap, 0)
                rr1, cc1 = min(r + tile - overlap, h), min(c + tile - overlap, w)
                if rr1 > rr0 and cc1 > cc0:
                    prob[:, rr0:rr1, cc0:cc1] += p[:, rr0 - r:rr1 - r, cc0 - c:cc1 - c]
                    n[rr0:rr1, cc0:cc1] += 1
    return prob / np.maximum(n, 1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("fold", type=int)
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--steps", type=int, default=300, help="batches per epoch")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--patch", type=int, default=96)
    ap.add_argument("--width", type=int, default=24)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", type=Path, default=Path("out/unet"))
    a = ap.parse_args(argv)
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    meta = json.loads((RASTERS / "meta.json").read_text())
    d = np.load("data/dataset.npz")
    folds = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes())
    train_rows = test_rows = None
    for k, tr, te in folds.splits(d["xy"]):
        if k == a.fold:
            train_rows, test_rows = tr, te
            break
    t0 = time.time()
    areas = load_areas()
    # Training pixels: nearest table row is a training row of this fold.
    centres, counts = [], np.zeros(3)
    for aid, ar in areas.items():
        tm = (ar["near"] >= 0) & train_rows[np.maximum(ar["near"], 0)]
        ar["target"] = np.where(tm, ar["y"] - 1, -100)
        idx = np.argwhere(tm)
        centres += [(aid, r, c) for r, c in idx[rng.choice(len(idx), min(len(idx), 4000), replace=False)]] if len(idx) else []
        counts += np.bincount(ar["y"][tm] - 1, minlength=3)
    weight = torch.tensor(counts.sum() / (3 * np.maximum(counts, 1)), dtype=torch.float32)
    print(f"fold {a.fold}: {int(counts.sum()):,} training pixels, {len(centres):,} patch centres, "
          f"loaded in {time.time() - t0:.0f} s", file=sys.stderr)

    model = UNet(len(meta["features"]), a.width)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=a.epochs * a.steps)
    loss_fn = nn.CrossEntropyLoss(weight=weight, ignore_index=-100)
    half = a.patch // 2
    for ep in range(a.epochs):
        model.train()
        tl, t = 0.0, time.time()
        for _ in range(a.steps):
            pick = rng.choice(len(centres), a.batch)
            xs, ys = [], []
            for i in pick:
                aid, r, c = centres[i]
                r += rng.integers(-half // 2, half // 2 + 1)
                c += rng.integers(-half // 2, half // 2 + 1)
                xs.append(crop(areas[aid]["X"], r - half, c - half, a.patch, 0))
                ys.append(crop(areas[aid]["target"], r - half, c - half, a.patch, -100))
            x = torch.from_numpy(np.stack(xs).astype(np.float32))
            y = torch.from_numpy(np.stack(ys))
            loss = loss_fn(model(x), y)
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            tl += loss.item()
        print(f"  epoch {ep + 1}/{a.epochs}: loss {tl / a.steps:.4f}, {time.time() - t:.0f} s", file=sys.stderr)

    # Predict every area holding test rows of this fold; read probabilities at those rows.
    proba = np.full((len(d["y"]), 3), np.nan, np.float32)
    for aid, ar in areas.items():
        sel = test_rows[ar["rows"]]
        if not sel.any():
            continue
        p = predict(model, ar["X"])
        r, c = ar["rc"][sel].T
        proba[ar["rows"][sel]] = p[:, r, c].T
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / f"fold{a.fold}.npz", proba=proba[test_rows], rows=np.flatnonzero(test_rows))
    torch.save(model.state_dict(), a.out / f"fold{a.fold}.pt")
    print(f"fold {a.fold} done in {time.time() - t0:.0f} s", file=sys.stderr)


if __name__ == "__main__":
    main()
