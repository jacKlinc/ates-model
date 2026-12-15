"""The training pipeline end to end on synthetic data: KMZs written here, the
elevation and land-cover fetchers replaced by functions of the map
coordinates (as in test_mapping), then build -> evaluate -> stack ->
calibrate -> smooth. Also the network fetchers in grid, with gdalwarp
replaced by a function that writes the raster it was asked for."""
import json
import pickle
import zipfile
from concurrent.futures import Future
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from ates_model import __main__ as cli
from ates_model import calibrate, dataset, grid, smooth, stack
from ates_model.folds import Folds
from ates_model.labels import load_areas
from ates_model.models import GBM

from test_mapping import fake_landcover, fake_mrdem

# ---- synthetic areas ---------------------------------------------------------

# (id, centre lat, lon): one per report region the model splits on.
AREAS = [(1, 50.00, -123.00), (2, 50.50, -117.40), (3, 49.30, -117.90)]
FAILING_AREA = 9
HALF = 0.008  # degrees: about 1.2 km by 1.8 km per area


def kml(name, lat, lon):
    w, e, s, n = lon - HALF, lon + HALF, lat - HALF, lat + HALF
    third = (e - w) / 3

    def poly(style, x0, x1):
        ring = f"{x0},{s} {x1},{s} {x1},{n} {x0},{n} {x0},{s}"
        return (f"<Placemark><styleUrl>{style}</styleUrl><Polygon><outerBoundaryIs><LinearRing>"
                f"<coordinates>{ring}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>")

    zones = "".join(poly(st, w + i * third, w + (i + 1) * third)
                    for i, st in enumerate(("#zone_green_style", "#zone_blue_style", "#zone_black_style")))
    return (f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f"<name>{name}</name>{poly('#area_styles', w, e)}{zones}</Document></kml>")


def write_data(folder: Path, areas) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    index = []
    for aid, lat, lon in areas:
        with zipfile.ZipFile(folder / f"{aid}.kmz", "w") as z:
            z.writestr("doc.kml", kml(f"Area {aid}", lat, lon))
        index.append({"id": aid, "file": f"{aid}.kmz", "name": f"Area {aid}", "centre": [lat, lon]})
    (folder / "index.json").write_text(json.dumps(index))
    return folder


class SerialExecutor:
    """ProcessPoolExecutor stand-in: runs each job at once, in this process,
    so the fetchers patched here are the ones used."""

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def submit(self, fn, *args, **kwargs):
        f = Future()
        try:
            f.set_result(fn(*args, **kwargs))
        except Exception as e:  # noqa: BLE001 - handed to the caller through the future
            f.set_exception(e)
        return f


def failing_mrdem(g, kind, out):
    raise RuntimeError("no elevation here")


def patch_world(mp):
    def mrdem(g, kind, out):
        # The failing area is the one far to the east.
        if g.x0 > 0 and g.epsg == 32613:
            return failing_mrdem(g, kind, out)
        return fake_mrdem(g, kind, out)
    mp.setattr(dataset, "fetch_mrdem", mrdem)
    mp.setattr(dataset, "fetch_landcover", fake_landcover)
    mp.setattr(dataset, "ProcessPoolExecutor", SerialExecutor)
    mp.setattr(GBM, "params", dict(GBM.params, n_estimators=20, min_child_samples=20, n_jobs=2))


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """dataset.build over three good areas and one whose elevation fetch fails."""
    mp = pytest.MonkeyPatch()
    patch_world(mp)
    root = tmp_path_factory.mktemp("pipeline")
    data = write_data(root / "ates", AREAS + [(FAILING_AREA, 50.0, -106.0)])
    out = root / "data" / "dataset.npz"
    dataset.build(data, root / "cache", out, stride=2, workers=1)
    yield root, data, out
    mp.undo()


@pytest.fixture
def world(monkeypatch):
    patch_world(monkeypatch)


# ---- dataset -----------------------------------------------------------------


def test_build_writes_table_and_metadata(built):
    _, _, out = built
    d = np.load(out)
    meta = json.loads(out.with_suffix(".json").read_text())
    assert set(np.unique(d["area"])) == {1, 2, 3}
    assert [f["id"] for f in meta["failed"]] == [FAILING_AREA]
    assert set(np.unique(d["y"])) == {1, 2, 3}
    assert set(np.unique(d["region"])) == {dataset.REGION_CODES[r] for r in ("sea-to-sky", "east-columbias", "elsewhere")}
    n = len(d["y"])
    for k in ("xy", "block", "boundary_m"):
        assert len(d[k]) == n
    assert sorted(meta["features"]) == sorted(k[2:] for k in d.files if k.startswith("f_"))
    assert d["pred_xy"].shape[1] == 2


def test_build_samples_every_stride_pixel(built):
    root, data, _ = built
    area = next(a for a in load_areas(data) if a.id == 1)
    with pytest.MonkeyPatch.context() as mp:
        patch_world(mp)
        one = dataset.build_area(area, root / "cache", 1)
        two = dataset.build_area(area, root / "cache", 2)
    assert 3.5 < len(one["y"]) / len(two["y"]) < 4.5


def test_boundary_distance_is_zero_only_far_from_nothing(built):
    _, _, out = built
    d = np.load(out)
    bd = d["boundary_m"]
    assert np.isfinite(bd).all() and bd.min() >= 30
    # The strips are ~400 m wide, so no labelled pixel is more than ~400 m from another class.
    assert bd.max() < 700


def test_blocks_are_unique_per_area(built):
    _, _, out = built
    d = np.load(out)
    assert (d["block"] // dataset.BLOCK_STRIDE == d["area"]).all()


def test_prediction_points_fill_the_regions():
    from pyproj import Transformer
    from ates_model.labels import REGIONS
    p = dataset.prediction_points(n=2000, seed=1)
    lon, lat = Transformer.from_crs(grid.ALBERS, "EPSG:4326", always_xy=True).transform(p[:, 0], p[:, 1])
    inside = np.zeros(len(p), bool)
    for s, w, n, e in REGIONS.values():
        inside |= (lat >= s) & (lat <= n) & (lon >= w) & (lon <= e)
    assert p.shape == (2000, 2) and inside.all()
    assert np.array_equal(p, dataset.prediction_points(n=2000, seed=1))


# ---- evaluate (python -m ates_model evaluate) --------------------------------


def write_autoates(folder: Path, d, area_id: int) -> None:
    """An AutoATES result for one area, in Albers, with every class 0-4 present."""
    xy = d["xy"][d["area"] == area_id]
    x0, y1 = xy.min(0) - 100
    x1, y0 = xy.max(0) + 100
    res = 30.0
    w, h = int((x1 - x0) / res) + 1, int((y0 - y1) / res) + 1
    a = (np.arange(w * h).reshape(h, w) % 5).astype(np.uint8)
    folder.mkdir(parents=True, exist_ok=True)
    with rasterio.open(folder / f"{area_id}.tif", "w", driver="GTiff", height=h, width=w, count=1, dtype="uint8",
                       crs=grid.ALBERS, transform=from_origin(x0, y0, res, res)) as ds:
        ds.write(a, 1)


def test_evaluate_writes_scores_for_every_model_and_fold(built, world, tmp_path):
    root, _, path = built
    d = np.load(path)
    write_autoates(tmp_path / "autoates", d, 1)
    (tmp_path / "autoates-noforest").mkdir()  # no results: skipped
    out = tmp_path / "out"
    cli.evaluate(path, out, k=3, buffer_m=200.0, models=["slope-rule", "gbm"],
                 autoates=(tmp_path / "autoates", tmp_path / "autoates-noforest", tmp_path / "missing"),
                 fold_kinds=("knndm", "areas"), cross=True)
    res = json.loads((out / "results.json").read_text())
    assert set(res["folds"]) == {"kNNDM blocks", "whole areas"}
    gbm = res["models"][GBM.name]
    assert {"kNNDM blocks", "whole areas", "cross-region", "autoates areas"} <= set(gbm)
    assert set(gbm["cross-region"]) == {"sea-to-sky", "east-columbias"}
    assert "AutoATES v2 (with forest)" in res["models"]
    assert 0 <= gbm["kNNDM blocks"]["all"]["macro_f1"] <= 1
    assert (out / "oof-gbm.npz").exists()
    assert "| Model | Test |" in (out / "results.md").read_text()
    # Folds are cached next to the table and reused while newer than it.
    cache = path.with_name("folds-knndm-3-200.pkl")
    assert cache.exists()
    before = cache.stat().st_mtime_ns
    cli.evaluate(path, out, k=3, buffer_m=200.0, models=["slope-rule"], autoates=(), fold_kinds=("knndm",), cross=False)
    assert cache.stat().st_mtime_ns == before


def test_autoates_predictions_fold_classes(built, tmp_path):
    _, _, path = built
    d = np.load(path)
    write_autoates(tmp_path / "a", d, 2)
    p = cli.autoates_predictions(tmp_path / "a", d["area"], d["xy"], None)
    assert set(np.unique(p[d["area"] == 2])) <= {1, 2, 3}
    assert (p[d["area"] != 2] == 0).all()


def test_main_dispatches(monkeypatch, tmp_path):
    calls = {}
    monkeypatch.setattr(cli.dataset, "build", lambda *a: calls.setdefault("build", a))
    monkeypatch.setattr(cli, "evaluate", lambda *a: calls.setdefault("evaluate", a))
    cli.main(["build", "--data", str(tmp_path), "--out", str(tmp_path / "t.npz"), "--stride", "3", "--workers", "2"])
    assert calls["build"] == (tmp_path, Path("data/cache"), tmp_path / "t.npz", 3, 2)
    cli.main(["evaluate", "--dataset", str(tmp_path / "t.npz"), "-k", "4", "--folds", "areas", "--no-cross",
              "--models", "gbm", "--autoates"])
    a = calls["evaluate"]
    assert a[0] == tmp_path / "t.npz" and a[2] == 4 and a[4] == ["gbm"] and a[6] == ["areas"] and a[7] is False
    monkeypatch.delenv("ATES_DATA", raising=False)
    with pytest.raises(SystemExit):
        cli.main(["build"])


# ---- stack -------------------------------------------------------------------


def test_stack_run_writes_out_of_fold_probabilities(built, world, tmp_path):
    _, _, path = built
    d = np.load(path)
    folds = Folds(fold=(d["area"] - 1) % 3, k=3, buffer_m=0.0, clusters=3, w=0.0,
                  cv_nnd=np.zeros(1), pred_nnd=np.zeros(1))
    fp = tmp_path / "folds.pkl"
    fp.write_bytes(pickle.dumps(folds))
    stack.run(path, tmp_path / "run", fp)
    for name in ("oof-stage1", "oof-stack"):
        o = np.load(tmp_path / "run" / f"{name}.npz")
        assert o["proba"].shape == (len(d["y"]), 3)
        assert np.allclose(o["proba"].sum(1), 1, atol=1e-4)
        assert np.array_equal(o["fold"], folds.fold)


# ---- calibrate ---------------------------------------------------------------


def oof_fixture(tmp_path, n=3000, seed=0):
    """Probabilities that understate challenging: weighting it up must help."""
    rng = np.random.default_rng(seed)
    y = rng.integers(1, 4, n).astype(np.uint8)
    proba = rng.dirichlet(np.ones(3), n).astype(np.float32)
    proba[np.arange(n), y - 1] += 0.5
    proba[:, 1] *= 0.4
    proba /= proba.sum(1, keepdims=True)
    fold = rng.integers(0, 3, n)
    region = rng.choice([0, 2, 3], n).astype(np.int8)
    bd = rng.uniform(30, 500, n).astype(np.float32)
    np.savez(tmp_path / "oof.npz", proba=proba, fold=fold)
    np.savez(tmp_path / "data.npz", y=y, region=region, boundary_m=bd)
    return proba, y, fold


def test_best_weights_raise_the_understated_class(tmp_path):
    proba, y, _ = oof_fixture(tmp_path)
    w2, w3 = calibrate.best_weights(proba, y)
    assert w2 > 1.0 and w2 > w3
    raw = calibrate.macro_f1(y, proba.argmax(1) + 1)
    assert calibrate.macro_f1(y, (proba * [1, w2, w3]).argmax(1) + 1) > raw


def test_best_weights_subsample_is_deterministic(tmp_path):
    proba, y, _ = oof_fixture(tmp_path)
    assert calibrate.best_weights(proba, y, sample=1000) == calibrate.best_weights(proba, y, sample=1000)


def test_tuned_uses_only_other_folds(tmp_path, monkeypatch):
    proba, y, fold = oof_fixture(tmp_path)
    seen = []
    real = calibrate.best_weights
    monkeypatch.setattr(calibrate, "best_weights", lambda p, yy: seen.append(len(yy)) or real(p, yy))
    pred, weights = calibrate.tuned(proba, fold, y)
    assert set(weights) == {0, 1, 2}
    assert seen == [int((fold != f).sum()) for f in range(3)]
    assert set(np.unique(pred)) <= {1, 2, 3}


def test_calibrate_main_and_by_boundary(tmp_path, capsys):
    oof_fixture(tmp_path)
    calibrate.main([str(tmp_path / "oof.npz"), str(tmp_path / "data.npz")])
    out = capsys.readouterr().out
    assert "weights per fold" in out and "| all |" in out and "| sea-to-sky |" in out and "| rockies |" not in out
    calibrate.by_boundary(tmp_path / "oof.npz", tmp_path / "data.npz")
    out = capsys.readouterr().out
    assert "0-60 m" in out and "300-inf m" in out


# ---- smooth ------------------------------------------------------------------


def test_smoothed_oof_window_one_matches_the_model(built, world):
    root, data, path = built
    d = np.load(path)
    X = {k[2:]: d[k] for k in d.files if k.startswith("f_")}
    fold = (d["area"] - 1) % 3
    models = {f: GBM().fit({k: v[fold != f] for k, v in X.items()}, d["y"][fold != f]) for f in range(3)}
    out = smooth.smoothed_oof(models, fold, d["area"], d["xy"], data, root / "cache", windows=(1, 5), threads=1)
    assert set(out) == {1, 5}
    direct = np.zeros(len(fold), np.uint8)
    for f, m in models.items():
        direct[fold == f] = m.predict({k: v[fold == f] for k, v in X.items()})
    # Window 1 is the model's own prediction at each pixel (features rebuilt from the same fakes).
    assert (out[1] == direct).mean() > 0.99
    assert set(np.unique(out[5])) <= {1, 2, 3}


def test_rowcol_inverts_centres():
    g = grid.Grid(32610, 500_000.0, 5_550_000.0, 50, 40)
    r, c = np.array([0, 10, 49]), np.array([0, 20, 39])
    xy = g.albers(r, c)
    rr, cc = smooth.rowcol(g, xy)
    assert np.array_equal(rr, r) and np.array_equal(cc, c)


# ---- grid: grid_for and the fetchers ------------------------------------------


def fake_gdalwarp(calls):
    """subprocess.run stand-in for gdalwarp: writes the raster asked for at the last argument."""
    def run(cmd, check, env, **kw):
        calls.append(cmd)
        x0, y1, x1, y0 = (float(v) for v in cmd[cmd.index("-te") + 1:cmd.index("-te") + 5])
        res = float(cmd[cmd.index("-tr") + 1])
        w, h = round((x1 - x0) / res), round((y0 - y1) / res)
        if "-ot" in cmd:  # elevation: a slope, with a no-data corner
            a = np.add.outer(np.arange(h), np.arange(w)).astype(np.float32)
            a[0, 0] = -32768
            dtype = "float32"
        else:  # WorldCover codes: trees on the left, water on the right
            a = np.where(np.arange(w)[None, :] < w // 2, 10, 80).repeat(h, 0).astype(np.uint8)
            dtype = "uint8"
        crs = cmd[cmd.index("-t_srs") + 1]
        with rasterio.open(cmd[-1], "w", driver="GTiff", height=h, width=w, count=1, dtype=dtype,
                           crs=crs, transform=from_origin(x0, y0, res, res)) as ds:
            ds.write(a, 1)
    return run


def test_grid_for_covers_the_area_with_margin(kmz_area):
    g = grid.grid_for(kmz_area)
    assert g.epsg == 32610 and g.res == grid.RES
    assert g.x0 % grid.RES == 0 and g.y0 % grid.RES == 0
    from pyproj import Transformer
    w, s, e, n = kmz_area.bounds()
    x, y = Transformer.from_crs("EPSG:4326", g.crs, always_xy=True).transform([w, e], [s, n])
    assert g.x0 <= min(x) - grid.MARGIN_M + grid.RES and g.x0 + g.ncols * g.res >= max(x) + grid.MARGIN_M - grid.RES
    assert g.y0 >= max(y) + grid.MARGIN_M - grid.RES and g.y0 - g.nrows * g.res <= min(y) - grid.MARGIN_M + grid.RES


@pytest.fixture
def kmz_area(tmp_path):
    return load_areas(write_data(tmp_path / "a", AREAS[:1]))[0]


@pytest.mark.parametrize("fetch", ["dem", "mrdem"])
def test_elevation_fetchers_warp_once_and_cache(fetch, kmz_area, tmp_path, monkeypatch):
    g = grid.Grid(32610, 500_000.0, 5_550_000.0, 20, 30)
    calls = []
    monkeypatch.setattr(grid.subprocess, "run", fake_gdalwarp(calls))
    out = tmp_path / f"{fetch}.tif"
    get = (lambda: grid.fetch_dem(g, out)) if fetch == "dem" else (lambda: grid.fetch_mrdem(g, "dtm", out))
    z = get()
    assert z.shape == g.shape and np.isnan(z[0, 0]) and np.isfinite(z[1:, 1:]).all()
    assert len(calls) == 1 and not out.with_suffix(".part.tif").exists()
    assert np.array_equal(get(), z, equal_nan=True) and len(calls) == 1  # cached
    if fetch == "dem":
        assert any("Copernicus_DSM_COG_10_N50_00_W123_00_DEM" in c for c in calls[0])
    else:
        assert any("mrdem-30-dtm" in c for c in calls[0])


def test_elevation_fetcher_rejects_a_wrong_shape(tmp_path, monkeypatch):
    g = grid.Grid(32610, 500_000.0, 5_550_000.0, 20, 30)
    monkeypatch.setattr(grid.subprocess, "run", fake_gdalwarp([]))
    grid.fetch_mrdem(g, "dsm", tmp_path / "x.tif")
    with pytest.raises(ValueError):
        grid.fetch_mrdem(grid.Grid(32610, 500_000.0, 5_550_000.0, 21, 30), "dsm", tmp_path / "x.tif")
    with pytest.raises(ValueError):
        grid.fetch_dem(grid.Grid(32610, 500_000.0, 5_550_000.0, 21, 30), tmp_path / "x.tif")


def test_landcover_shares_per_pixel(tmp_path, monkeypatch):
    g = grid.Grid(32610, 500_000.0, 5_550_000.0, 10, 8)
    calls = []
    monkeypatch.setattr(grid.subprocess, "run", fake_gdalwarp(calls))
    lc = grid.fetch_landcover(g, tmp_path / "lc.tif")
    assert set(lc) == set(grid.COVER_GROUPS)
    total = sum(lc.values())
    assert np.allclose(total, 1)
    assert lc["trees"][:, :4].min() == 1 and lc["water"][:, 4:].min() == 1
    assert any("ESA_WorldCover_10m_2021_v200_N48W123_Map" in c for c in calls[0])
    grid.fetch_landcover(g, tmp_path / "lc.tif")
    assert len(calls) == 1


def test_dem_tiles_cover_the_box():
    assert grid._dem_tiles(-123.5, 49.5, -122.5, 50.5) == [
        "N49_00_W124_00", "N49_00_W123_00", "N50_00_W124_00", "N50_00_W123_00"]
