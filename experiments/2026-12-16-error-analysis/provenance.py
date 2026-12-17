"""Does anything recorded about how an area was mapped explain its labelling bias?

The KMZs carry no dates or ATES version, and their zone descriptions are the
trip planner's ATES v1 boilerplate. What they do carry: the area id (likely
creation order), optional extras (avalanche paths, decision points, access
routes), and the zone polygons themselves, whose geometry shows how they were
drawn: hand-digitised outlines have irregular vertices; outlines converted
from a raster have axis-aligned steps at the cell size.

Per area this computes those descriptors and relates them to the baseline
GBM's interior signed bias and accuracy. Aggregates only.

    ATES_DATA=... uv run python experiments/2026-12-16-error-analysis/provenance.py out/canopy/baseline/oof-gbm.npz experiments/2026-12-16-error-analysis
"""
import json
import os
import pickle
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

from ates_model.calibrate import tuned


def geometry(kml: str):
    """Vertex spacing and share of axis-aligned segments over zone polygons."""
    lens, aligned, nzones = [], [], 0
    for pm in re.findall(r"<Placemark>(.*?)</Placemark>", kml, re.S):
        if not re.search(r"#zone_\w+_style", pm):
            continue
        nzones += 1
        for ring in re.findall(r"<coordinates>(.*?)</coordinates>", pm, re.S):
            pts = np.array([[float(v) for v in p.split(",")[:2]] for p in ring.split()])
            if len(pts) < 4:
                continue
            lat = np.radians(pts[:, 1].mean())
            xy = np.column_stack([pts[:, 0] * 111320 * np.cos(lat), pts[:, 1] * 110540])
            dv = np.diff(xy, axis=0)
            L = np.hypot(dv[:, 0], dv[:, 1])
            ok = L > 0.5
            ang = np.degrees(np.arctan2(dv[ok, 1], dv[ok, 0])) % 90
            lens.append(L[ok])
            aligned.append((np.minimum(ang, 90 - ang) < 1.0))
    L = np.concatenate(lens) if lens else np.array([np.nan])
    A = np.concatenate(aligned) if aligned else np.array([np.nan])
    return {"zones": nzones, "vertex_spacing_m": float(np.median(L)), "axis_aligned_share": float(np.mean(A))}


def describe(path: Path):
    k = zipfile.ZipFile(path).read("doc.kml").decode("utf8", "replace")
    styles = re.findall(r"<styleUrl>#([^<]*)</styleUrl>", k)
    d = geometry(k)
    d["avalanche_paths"] = styles.count("avalanche_path_styles")
    d["decision_points"] = styles.count("decision_point_styles")
    d["access_routes"] = styles.count("access_road_styles")
    d["pois"] = sum(s.startswith("point_of_interest") for s in styles)
    return d


def main(gbm: Path, out_dir: Path):
    data = Path(os.environ["ATES_DATA"])
    index = json.loads((data / "index.json").read_text())
    meta = {e["id"]: {"id": e["id"], **describe(data / e["file"])} for e in index}
    d = np.load("data/dataset.npz")
    fold = pickle.loads(Path("data/folds-knndm-5-1000.pkl").read_bytes()).fold
    y, area, bd = d["y"], d["area"], d["boundary_m"]
    p, _ = tuned(np.load(gbm)["proba"], fold, y)
    ids = [a for a in np.unique(area) if (bd[area == a] > 150).sum() >= 500]
    bias, acc, iacc, lab = [], [], [], []
    for a in ids:
        s, si = area == a, (area == a) & (bd > 150)
        bias.append((p[si].astype(int) - y[si]).mean())
        acc.append((p[s] == y[s]).mean())
        iacc.append((p[si] == y[si]).mean())
        lab.append(y[s].mean())
    bias, acc, iacc, lab = map(np.array, (bias, acc, iacc, lab))
    keys = ["id", "zones", "vertex_spacing_m", "axis_aligned_share", "avalanche_paths", "decision_points", "access_routes", "pois"]
    M = {k: np.array([meta[a][k] for a in ids], float) for k in keys}
    R = {"areas": len(ids), "descriptor_quantiles_10_50_90": {k: np.round(np.nanquantile(v, [.1, .5, .9]), 3).tolist() for k, v in M.items()},
         "spearman_vs_interior_bias": {}, "spearman_vs_interior_abs_bias": {}, "spearman_vs_interior_accuracy": {}}
    for k, v in M.items():
        for name, t in (("spearman_vs_interior_bias", bias), ("spearman_vs_interior_abs_bias", np.abs(bias)), ("spearman_vs_interior_accuracy", iacc)):
            r = spearmanr(v, t, nan_policy="omit")
            R[name][k] = {"rho": round(float(r.statistic), 3), "p": float(f"{r.pvalue:.2g}")}
    # Groups that might be distinct projects.
    groups = {"has_avalanche_paths": M["avalanche_paths"] > 0, "has_decision_points": M["decision_points"] > 0,
              "raster_like_outlines (axis-aligned share > 0.5)": M["axis_aligned_share"] > 0.5,
              "id_first_half": M["id"] <= np.median(M["id"])}
    R["groups"] = {g: {"areas_true": int(m.sum()), "bias_true": round(float(bias[m].mean()), 3), "bias_false": round(float(bias[~m].mean()), 3),
                       "interior_acc_true": round(float(iacc[m].mean()), 3), "interior_acc_false": round(float(iacc[~m].mean()), 3)}
                   for g, m in groups.items()}
    # How much of the between-area bias could these explain? Leave-one-area-out
    # linear fit of bias on the descriptors.
    X = np.column_stack([np.nan_to_num((v - np.nanmean(v)) / (np.nanstd(v) or 1)) for v in M.values()] + [np.ones(len(ids))])
    pred = np.empty(len(ids))
    for i in range(len(ids)):
        m = np.arange(len(ids)) != i
        pred[i] = X[i] @ np.linalg.lstsq(X[m], bias[m], rcond=None)[0]
    R["loo_r2_bias_from_descriptors"] = round(float(1 - ((bias - pred) ** 2).sum() / ((bias - bias.mean()) ** 2).sum()), 3)
    (out_dir / "provenance.json").write_text(json.dumps(R, indent=1))
    print(json.dumps(R, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
