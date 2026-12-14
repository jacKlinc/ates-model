"""Drainage basins, used as the blocks for spatial cross-validation.

ATES zones mostly follow ridges and gullies, and avalanche runout stays in
its drainage, so blocks that follow drainages split the labels with less
leakage than a square grid.
"""
from __future__ import annotations

import heapq

import numpy as np

_NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def flow(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Receivers and processing order by priority flood (Barnes et al. 2014).

    Returns (recv, order): recv[i] is the flat index each cell drains to, -1
    for outlets (the grid edge and cells next to no data); order lists the
    cells outlets first, so every cell comes after the cell it drains to.
    Pits are filled implicitly, and flats drain towards where they were
    first reached.
    """
    nrows, ncols = z.shape
    flat = z.ravel()
    valid = ~np.isnan(flat)
    recv = np.full(flat.size, -1, np.int64)
    seen = ~valid.copy()
    heap: list[tuple[float, int, int]] = []
    count = 0
    nan = ~valid.reshape(z.shape)
    edge = np.zeros(z.shape, bool)
    edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
    if nan.any():
        from scipy.ndimage import binary_dilation
        edge |= binary_dilation(nan, np.ones((3, 3), bool))
    for i in np.flatnonzero(edge.ravel() & valid):
        heapq.heappush(heap, (float(flat[i]), count, int(i)))
        count += 1
        seen[i] = True
    order = []
    while heap:
        level, _, c = heapq.heappop(heap)
        order.append(c)
        r, q = divmod(c, ncols)
        for dr, dq in _NEIGHBOURS:
            rr, qq = r + dr, q + dq
            if 0 <= rr < nrows and 0 <= qq < ncols:
                n = rr * ncols + qq
                if not seen[n]:
                    seen[n] = True
                    recv[n] = c
                    heapq.heappush(heap, (max(float(flat[n]), level), count, n))
                    count += 1
    return recv, np.asarray(order, np.int64)


def accumulation(recv: np.ndarray, order: np.ndarray) -> np.ndarray:
    """Number of cells draining through each cell, itself included."""
    acc = np.zeros(recv.size, np.int64)
    acc[order] = 1
    for c in order[::-1]:
        r = recv[c]
        if r >= 0:
            acc[r] += acc[c]
    return acc


def basins(z: np.ndarray, res: float, min_area_m2: float = 2e6, flow_=None) -> np.ndarray:
    """Sub-basin id per pixel (int32, -1 for no data).

    Channels start where at least min_area_m2 drains through a cell. Each
    channel link, from its head or a confluence down to the next confluence,
    gets one id, shared by every cell draining straight into it. Basins
    smaller than a quarter of min_area_m2 are merged into the basin they
    drain to, so short links between close confluences don't make slivers.
    """
    recv, order = flow_ if flow_ is not None else flow(z)
    acc = accumulation(recv, order)
    min_cells = max(1, int(round(min_area_m2 / (res * res))))
    stream = acc >= min_cells
    nup = np.zeros(recv.size, np.int32)
    s = order[stream[order]]
    rs = recv[s]
    np.add.at(nup, rs[(rs >= 0) & stream[np.maximum(rs, 0)]], 1)

    label = np.full(recv.size, -1, np.int64)
    outlet_of = []
    for c in order:
        r = recv[c]
        if r < 0 or (stream[c] and not (stream[r] and nup[r] == 1)):
            label[c] = len(outlet_of)
            outlet_of.append(c)
        else:
            label[c] = label[r]

    # Merge small basins downstream. Outlets are in drainage order, so a
    # basin's downstream basin is final before the basin itself.
    size = np.bincount(label[order], minlength=len(outlet_of))
    final = np.arange(len(outlet_of))
    for b, c in enumerate(outlet_of):
        r = recv[c]
        if size[b] * 4 < min_cells and r >= 0:
            final[b] = final[label[r]]
    out = np.full(recv.size, -1, np.int64)
    out[order] = final[label[order]]
    # Renumber densely.
    ids, dense = np.unique(out[out >= 0], return_inverse=True)
    out[out >= 0] = dense
    return out.reshape(z.shape).astype(np.int32)
