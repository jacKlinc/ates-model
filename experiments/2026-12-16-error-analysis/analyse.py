"""Where does the one-stage GBM go wrong, and is the error learnable?

Reads the baseline table (data/dataset.npz), the cached kNNDM folds and the
baseline's out-of-fold probabilities, applies the same per-fold tuning as
every experiment, and writes aggregate tables to analysis.json (no labels,
no coordinates).

    uv run python experiments/2026-12-16-error-analysis/analyse.py out/canopy/baseline/oof-gbm.npz experiments/2026-12-16-error-analysis
"""
import json
import pickle
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from ates_model.calibrate import tuned
from ates_model.dataset import REGION_CODES
from ates_model.evaluate import confusion, scores

CLS = ["simple", "challenging", "complex"]
BANDS = {"0-60 m": (0, 60), "60-150 m": (60, 150), "over 150 m": (150, np.inf)}


def f1(y, p):
    return round(scores(confusion(y, p))["macro_f1"], 4)


def strata(name, v, edges, y, p, out):
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        s = (v >= lo) & (v < hi)
        if s.sum() < 2000:
            continue
        rows.append({"bin": f"{lo:g}-{hi:g}", "share": round(float(s.mean()), 4),
                     "error": round(float((p[s] != y[s]).mean()), 4),
                     "label_mix": np.round(np.bincount(y[s], minlength=4)[1:] / s.sum(), 3).tolist()})
    out[name] = rows


def oracle_area_weights(proba, y, area):
    """Per-area class weights fitted on the area itself: an upper bound on what
    knowing an area's labelling 'style' could add."""
    pred = np.empty_like(y)
    grid = [np.array([a, 1.0, c]) for a in np.geomspace(0.25, 4, 13) for c in np.geomspace(0.25, 4, 13)]
    for a in np.unique(area):
        s = area == a
        best, bp = -1, None
        for w in grid:
            pp = (proba[s] * w).argmax(1) + 1
            acc = (pp == y[s]).mean()
            if acc > best:
                best, bp = acc, pp
        pred[s] = bp
    return pred


def main(gbm_path: Path, out_dir: Path):
    d = np.load("data/dataset.npz")
    fold = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes()).fold
    proba = np.load(gbm_path)["proba"]
    y, area, region, bd = d["y"], d["area"], d["region"], d["boundary_m"]
    p, _ = tuned(proba, fold, y)
    names = sorted(k[2:] for k in d.files if k.startswith("f_"))
    F = {n: d[f"f_{n}"] for n in names}
    wrong = p != y
    interior = bd > 150
    R = {"pixels": int(len(y)), "macro_f1": f1(y, p)}

    # 1. Where the errors are.
    R["bands"] = {}
    for name, (lo, hi) in BANDS.items():
        s = (bd > lo) & (bd <= hi) if lo else bd <= hi
        m = np.array(scores(confusion(y[s], p[s]))["confusion"])
        R["bands"][name] = {"share_of_pixels": round(float(s.mean()), 4), "share_of_errors": round(float(wrong[s].sum() / wrong.sum()), 4),
                            "error_rate": round(float(wrong[s].mean()), 4), "f1": f1(y[s], p[s]),
                            "confusion_rows_label_cols_pred": m.tolist()}
    # Error pairs in the interior.
    pairs = {}
    for a in (1, 2, 3):
        for b in (1, 2, 3):
            if a != b:
                pairs[f"{CLS[a-1]} -> {CLS[b-1]}"] = round(float((interior & (y == a) & (p == b)).sum() / (interior & wrong).sum()), 4)
    R["interior_error_pairs"] = dict(sorted(pairs.items(), key=lambda kv: -kv[1]))
    # Confidence of interior errors.
    conf = proba.max(1)
    R["interior_confident_wrong"] = {"share_of_interior_errors_with_p_over_0.7": round(float((conf[interior & wrong] > 0.7).mean()), 4),
                                     "share_of_interior_correct_with_p_over_0.7": round(float((conf[interior & ~wrong] > 0.7).mean()), 4)}

    # 2. Interior error by terrain strata.
    S = {}
    yi, pi = y[interior], p[interior]
    strata("slope_deg", F["slope"][interior], [0, 10, 20, 25, 30, 35, 40, 45, 90], yi, pi, S)
    strata("slope_mean_450_deg", F["slope_mean_450"][interior], [0, 10, 15, 20, 25, 30, 35, 90], yi, pi, S)
    strata("trees_share_210", F["lc_trees_210"][interior], [0, 0.1, 0.3, 0.5, 0.7, 0.9, 1.01], yi, pi, S)
    strata("canopy_h_m", F["canopy_h"][interior], [0, 1, 5, 10, 15, 20, 60], yi, pi, S)
    strata("m_above_treeline", F["above_treeline"][interior], [-3000, -300, -100, 0, 100, 300, 3000], yi, pi, S)
    strata("release_frac_450", F["release_frac_450"][interior], [0, 0.01, 0.05, 0.15, 0.3, 1.01], yi, pi, S)
    strata("alpha_deg", F["alpha"][interior], [0, 15, 20, 25, 30, 35, 90], yi, pi, S)
    strata("relief_1500_m", F["relief_1500"][interior], [0, 300, 500, 700, 900, 3000], yi, pi, S)
    strata("tpi_450_m", F["tpi_450"][interior], [-500, -50, -15, 15, 50, 500], yi, pi, S)
    R["interior_by_terrain"] = S
    R["interior_by_region"] = {k: {"share": round(float((region[interior] == c).mean()), 4), "error": round(float(wrong[interior][region[interior] == c].mean()), 4)}
                               for k, c in REGION_CODES.items() if (region[interior] == c).any()}

    # 3. Concentration by area.
    ids = np.unique(area)
    acc = np.array([1 - wrong[area == a].mean() for a in ids])
    ierr = np.array([(wrong & interior & (area == a)).sum() for a in ids])
    order = np.argsort(-ierr)
    cum = np.cumsum(ierr[order]) / ierr.sum()
    R["areas"] = {"n": int(len(ids)), "accuracy_quantiles_10_25_50_75_90": np.round(np.quantile(acc, [.1, .25, .5, .75, .9]), 3).tolist(),
                  "share_of_interior_errors_in_worst_10pct_areas": round(float(cum[int(len(ids) * 0.1) - 1]), 4),
                  "share_of_interior_errors_in_worst_25pct_areas": round(float(cum[int(len(ids) * 0.25) - 1]), 4),
                  "share_of_interior_pixels_in_worst_25pct_areas": round(float(np.isin(area[interior], ids[order[:int(len(ids) * .25)]]).mean()), 4)}
    # Systematic per-area bias: signed mean (pred - label) over interior.
    bias = np.array([(p[interior & (area == a)].astype(int) - y[interior & (area == a)]).mean() if (interior & (area == a)).any() else 0 for a in ids])
    R["areas"]["interior_signed_bias_quantiles_10_50_90"] = np.round(np.quantile(bias, [.1, .5, .9]), 3).tolist()
    # How much interior error goes the way of its area's bias (systematic) rather than against it?
    ab = dict(zip(ids, bias))
    e = interior & wrong
    sgn = np.sign(p[e].astype(int) - y[e])
    R["areas"]["interior_errors_in_direction_of_area_bias"] = round(float((sgn == np.sign([ab[a] for a in area[e]])).mean()), 4)
    # Oracle: per-area class weights fitted on the area itself.
    po = oracle_area_weights(proba, y, area)
    R["oracle_per_area_weights"] = {"macro_f1": f1(y, po), "interior_f1": f1(y[interior], po[interior]),
                                    "note": "upper bound: weights fitted on each area's own labels"}

    # 4. Label consistency: do similar pixels elsewhere carry the same label?
    rng = np.random.default_rng(0)
    X = np.column_stack([np.nan_to_num(F[n]) for n in names]).astype(np.float32)
    X = (X - X.mean(0)) / (X.std(0) + 1e-6)
    # Weight features by the GBM's view: project onto top principal components.
    sub = rng.choice(len(y), 300_000, replace=False)
    U, s, Vt = np.linalg.svd(X[sub] - X[sub].mean(0), full_matrices=False)
    Z = X @ Vt[:12].T
    ref = rng.choice(len(y), 600_000, replace=False)
    tree = cKDTree(Z[ref])
    q = rng.choice(np.flatnonzero(interior), 40_000, replace=False)
    _, nn = tree.query(Z[q], k=60)
    agree = np.empty(len(q))
    for i, (qi, row) in enumerate(zip(q, nn)):
        r = ref[row]
        r = r[area[r] != area[qi]][:25]  # neighbours from other areas only
        agree[i] = (y[r] == y[qi]).mean() if len(r) else np.nan
    w = wrong[q]
    R["label_consistency_interior"] = {
        "note": "share of a pixel's 25 nearest neighbours in feature space (other areas only) that carry the same label",
        "correct_pixels_mean": round(float(np.nanmean(agree[~w])), 3),
        "wrong_pixels_mean": round(float(np.nanmean(agree[w])), 3),
        "wrong_pixels_with_agreement_below_0.3": round(float(np.nanmean(agree[w] < 0.3)), 3),
        "wrong_pixels_with_agreement_over_0.5": round(float(np.nanmean(agree[w] > 0.5)), 3)}

    # Mid-slope terrain, where most interior errors are: is the slope distribution
    # (ATES Table 6 uses percentiles) informative beyond the mean the model sees?
    mid = interior & (F["slope_mean_450"] >= 15) & (F["slope_mean_450"] < 30)
    R["mid_slope_terrain"] = {"share_of_interior_pixels": round(float(mid.sum() / interior.sum()), 4),
                              "share_of_interior_errors": round(float((mid & wrong).sum() / (interior & wrong).sum()), 4),
                              "error_rate": round(float(wrong[mid].mean()), 4), "f1": f1(y[mid], p[mid])}
    (out_dir / "analysis.json").write_text(json.dumps(R, indent=1))
    print(json.dumps(R, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
