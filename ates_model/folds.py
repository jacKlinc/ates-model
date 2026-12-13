"""Spatial cross-validation folds.

- buffered_train: drops training pixels within a buffer of the test pixels,
  so neighbourhood features and hand-drawn zones don't leak across the
  boundary.
- knndm: k-fold nearest-neighbour distance matching (Linnenbrink et al.
  2024, doi:10.5194/gmd-17-5897-2024), over drainage blocks. It picks how
  coarsely to group blocks into folds so the distances from test pixels to
  the nearest training pixel match the distances from the map's pixels to
  the nearest labelled pixel.
- area_folds: whole ATES areas per fold, for comparison.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import wasserstein_distance
from sklearn.cluster import KMeans


def buffered_train(xy: np.ndarray, test: np.ndarray, buffer_m: float, candidates: np.ndarray | None = None) -> np.ndarray:
    """Mask of training pixels: not test, and further than buffer_m from every test pixel."""
    train = ~test if candidates is None else (candidates & ~test)
    if buffer_m <= 0 or not test.any():
        return train
    tree = cKDTree(xy[test])
    idx = np.flatnonzero(train)
    d, _ = tree.query(xy[idx], k=1, distance_upper_bound=buffer_m)
    out = np.zeros_like(train)
    out[idx[np.isinf(d)]] = True
    return out


def nnd(from_xy: np.ndarray, to_xy: np.ndarray) -> np.ndarray:
    """Distance from each point in from_xy to its nearest point in to_xy."""
    d, _ = cKDTree(to_xy).query(from_xy, k=1)
    return d


def _assign(cluster: np.ndarray, weight: np.ndarray, k: int) -> np.ndarray:
    """Clusters to k folds, largest first into the lightest fold."""
    totals = np.bincount(cluster, weights=weight)
    fold_of = np.zeros(totals.size, np.int64)
    load = np.zeros(k)
    for c in np.argsort(-totals):
        f = int(np.argmin(load))
        fold_of[c] = f
        load[f] += totals[c]
    return fold_of


def cv_nnd(xy, fold, k, buffer_m, sample=3000, rng=None) -> np.ndarray:
    """Sample of distances from test pixels to the nearest (buffered) training pixel."""
    rng = rng or np.random.default_rng(0)
    out = []
    for f in range(k):
        test = fold == f
        if not test.any() or test.all():
            continue
        train = buffered_train(xy, test, buffer_m)
        if not train.any():
            continue
        t = np.flatnonzero(test)
        t = rng.choice(t, min(sample // k, t.size), replace=False)
        out.append(nnd(xy[t], xy[train]))
    return np.concatenate(out) if out else np.empty(0)


@dataclass
class Folds:
    fold: np.ndarray        # fold per pixel
    k: int
    buffer_m: float
    clusters: int           # how many groups of blocks kNNDM chose
    w: float                # Wasserstein distance between the two NND distributions
    cv_nnd: np.ndarray      # sample of test-to-train distances
    pred_nnd: np.ndarray    # sample of map-to-labels distances

    def splits(self, xy: np.ndarray):
        """(train mask, test mask) per fold, training pixels buffered."""
        for f in range(self.k):
            test = self.fold == f
            yield f, buffered_train(xy, test, self.buffer_m), test


def knndm(xy: np.ndarray, block: np.ndarray, pred_xy: np.ndarray, k: int = 5, buffer_m: float = 1000.0,
          candidates: int = 12, sample: int = 3000, seed: int = 0) -> Folds:
    """Group blocks into k folds by kNNDM.

    For each candidate number of groups q (k groups is the coarsest split, one
    group per block the finest), cluster block centroids into q groups with
    k-means, deal the groups into k folds, and measure the test-to-train
    nearest-neighbour distances. Keep the q whose distances best match the
    map-to-labels distances (lowest Wasserstein distance).
    """
    rng = np.random.default_rng(seed)
    blocks, inv, counts = np.unique(block, return_inverse=True, return_counts=True)
    cent = np.zeros((blocks.size, 2))
    np.add.at(cent, inv, xy)
    cent /= counts[:, None]
    pred_nnd = nnd(pred_xy[rng.choice(len(pred_xy), min(sample, len(pred_xy)), replace=False)], xy)

    qs = np.unique(np.geomspace(k, blocks.size, candidates).round().astype(int))
    best = None
    for q in qs:
        if q >= blocks.size:
            cl = np.arange(blocks.size)
        else:
            cl = KMeans(n_clusters=int(q), n_init=3, random_state=seed).fit_predict(cent, sample_weight=counts)
        fold = _assign(cl, counts.astype(float), k)[cl][inv]
        cv = cv_nnd(xy, fold, k, buffer_m, sample, rng)
        if cv.size == 0:
            continue
        w = wasserstein_distance(cv, pred_nnd)
        if best is None or w < best.w:
            best = Folds(fold, k, buffer_m, int(min(q, blocks.size)), float(w), cv, pred_nnd)
    if best is None:
        raise ValueError("no usable folds")
    return best


def area_folds(area: np.ndarray, xy: np.ndarray, pred_xy: np.ndarray, k: int = 5, buffer_m: float = 1000.0,
               sample: int = 3000, seed: int = 0) -> Folds:
    """Whole areas per fold, dealt out largest first."""
    ids, inv, counts = np.unique(area, return_inverse=True, return_counts=True)
    rng = np.random.default_rng(seed)
    perm = rng.permutation(ids.size)  # break ties between equal-size areas randomly
    fold_of = np.zeros(ids.size, np.int64)
    fold_of[perm] = _assign(np.arange(ids.size), counts[perm].astype(float), k)
    fold = fold_of[inv]
    pred_nnd = nnd(pred_xy[rng.choice(len(pred_xy), min(sample, len(pred_xy)), replace=False)], xy)
    cv = cv_nnd(xy, fold, k, buffer_m, sample, rng)
    return Folds(fold, k, buffer_m, int(ids.size), float(wasserstein_distance(cv, pred_nnd)), cv, pred_nnd)
