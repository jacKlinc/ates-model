"""Map building (mapping), the shared prediction step (predict) and the
expert-map test (external), on synthetic terrain: the network fetchers are
replaced by functions of the map coordinates, so neighbouring chunks see the
same ground."""
import io
import json
import pickle
import shutil

import numpy as np
import pytest
import rasterio

from ates_model import external, features, mapping, predict
from ates_model.folds import Folds
from ates_model.grid import RES, Grid
from ates_model.models import GBM
from ates_model.stack import WINDOWS

# ---- synthetic world ------------------------------------------------------


def terrain(grid: Grid) -> np.ndarray:
    """Ridges and valleys, 0-60 degree slopes, as a function of UTM x, y."""
    r, c = np.mgrid[0:grid.nrows, 0:grid.ncols]
    x, y = grid.centres(r, c)
    return (2000 + 1200 * np.sin(x / 1200) * np.cos(y / 1500) + 0.04 * (x % 4000)).astype(np.float32)


def fake_mrdem(grid, kind, out):
    z = terrain(grid)
    if kind == "dsm":
        r, c = np.mgrid[0:grid.nrows, 0:grid.ncols]
        x, _ = grid.centres(r, c)
        z = z + np.where((x // 900) % 2 == 0, 20, 0).astype(np.float32)  # forest bands
    return z


def fake_landcover(grid, out):
    r, c = np.mgrid[0:grid.nrows, 0:grid.ncols]
    _, y = grid.centres(r, c)
    water = ((y // 600) % 7 == 0).astype(np.float32)  # lake strips
    zero = np.zeros(grid.shape, np.float32)
    return {"trees": zero, "open": 1 - water, "bare": zero, "ice": zero, "water": water}


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setattr(predict, "fetch_mrdem", fake_mrdem)
    monkeypatch.setattr(predict, "fetch_landcover", fake_landcover)


@pytest.fixture
def small_gbm(monkeypatch):
    monkeypatch.setattr(GBM, "params", dict(GBM.params, n_estimators=30, min_child_samples=20, n_jobs=2))


def slope_class(slope):
    return np.where(slope < 25, 1, np.where(slope < 35, 2, 3)).astype(np.uint8)


@pytest.fixture(scope="module")
def model_dir(tmp_path_factory):
    """mapping.train on a dataset sampled from synthetic grids, labels by slope."""
    mp = pytest.MonkeyPatch()
    mp.setattr(GBM, "params", dict(GBM.params, n_estimators=30, min_child_samples=20, n_jobs=2))
    d = tmp_path_factory.mktemp("model")
    X, y, xy, area = {}, [], [], []
    from ates_model import drainage
    for a, x0 in enumerate((500_000.0, 520_000.0, 540_000.0)):
        g = Grid(32610, x0, 5_550_000.0, 120, 120)
        dtm = fake_mrdem(g, "dtm", None)
        f = features.compute(dtm, fake_mrdem(g, "dsm", None), g.res, flow=drainage.flow(dtm),
                             landcover=fake_landcover(g, None))
        r, c = np.mgrid[0:120:2, 0:120:2]
        r, c = r.ravel(), c.ravel()
        for k, v in f.items():
            X.setdefault(k, []).append(v[r, c])
        y.append(slope_class(f["slope"][r, c]))
        xy.append(np.column_stack(g.centres(r, c)))
        area.append(np.full(len(r), a))
    X = {k: np.concatenate(v) for k, v in X.items()}
    y, xy, area = np.concatenate(y), np.concatenate(xy), np.concatenate(area)
    np.savez(d / "dataset.npz", y=y, xy=xy, area=area, **{f"f_{k}": v for k, v in X.items()})
    folds = Folds(fold=area % 3, k=3, buffer_m=0.0, clusters=3, w=0.0, cv_nnd=np.zeros(1), pred_nnd=np.zeros(1))
    (d / "folds-knndm-5-1000.pkl").write_bytes(pickle.dumps(folds))
    mapping.train(d / "dataset.npz", d / "final")
    mp.undo()
    return d / "final"


# ---- predict.classes ---------------------------------------------------------


def proba_of(*rows):
    return np.array(rows, np.float32).reshape(1, -1, 3)


def test_classes_most_likely_and_no_data():
    p = proba_of([0.6, 0.3, 0.1], [0.1, 0.5, 0.4], [0.2, 0.3, 0.5], [np.nan] * 3)
    assert predict.classes(p, RES).tolist() == [[1, 2, 3, 0]]


def test_classes_weights_tip_close_calls_up_only():
    close = [0.40, 0.35, 0.25]  # simple by a little
    clear = [0.80, 0.15, 0.05]  # simple by a lot
    p = proba_of(close, clear)
    assert predict.classes(p, RES).tolist() == [[1, 1]]
    assert predict.classes(p, RES, weights=(1.6, 1.8)).tolist() == [[2, 1]]
    # 0.25 * 1.8 = 0.45 beats 0.40 and 0.35 * 1.2
    assert predict.classes(p, RES, weights=(1.2, 1.8)).tolist() == [[3, 1]]
    # Weights below 1 lean down.
    assert predict.classes(proba_of([0.3, 0.36, 0.34]), RES, weights=(0.8, 0.6)).tolist() == [[1]]


def test_classes_buffer_radius_is_exact():
    n = 21
    p = np.zeros((n, n, 3), np.float32)
    p[..., 0] = 1
    p[10, 10] = [0, 0, 1]  # one complex pixel
    p[0, :] = np.nan       # a no-data row
    for buffer_m, r in ((0, 0), (30, 1), (60, 2), (75, 2), (90, 3)):
        cls = predict.classes(p, RES, buffer_m=buffer_m)
        want = np.ones((n, n), np.uint8)
        want[10 - r:11 + r, 10 - r:11 + r] = 3
        want[0, :] = 0
        assert (cls == want).all(), buffer_m


def test_classes_buffer_never_fills_no_data():
    p = np.full((5, 5, 3), np.nan, np.float32)
    p[2, 2] = [0, 0, 1]
    cls = predict.classes(p, RES, buffer_m=90)
    assert cls[2, 2] == 3 and (cls.sum() == 3)


def test_classes_safe_never_lowers_a_rating():
    rng = np.random.default_rng(1)
    p = rng.dirichlet([1, 1, 1], size=(40, 40)).astype(np.float32)
    base = predict.classes(p, RES)
    safe = predict.classes(p, RES, **predict.SAFE)
    assert (safe >= base).all() and (safe > base).any()


# ---- predict.windowed ------------------------------------------------------


def test_windowed_averages_only_pixels_on_the_dem():
    rng = np.random.default_rng(2)
    p = rng.dirichlet([1, 1, 1], size=(80, 80)).astype(np.float32)
    ok = rng.random((80, 80)) > 0.3
    p[~ok] = 99  # must not leak into the means
    ctx = predict.windowed(p, ok)
    assert set(ctx) == {f"ctx_p{c}_{w}" for c in (1, 2, 3) for w in WINDOWS}
    for w in WINDOWS:
        s = 2 * w  # w cells of 60 m are 2w pixels of 30 m
        r0, c0 = 40 - s // 2, 40 - s // 2  # scipy's even-window origin
        win, have = p[r0:r0 + s, c0:c0 + s], ok[r0:r0 + s, c0:c0 + s]
        for c in range(3):
            assert ctx[f"ctx_p{c + 1}_{w}"][40, 40] == pytest.approx(win[..., c][have].mean(), abs=1e-5)


def test_windowed_constant_field_stays_constant_up_to_edges():
    p = np.broadcast_to(np.array([0.2, 0.3, 0.5], np.float32), (50, 50, 3)).copy()
    ctx = predict.windowed(p, np.ones((50, 50), bool))
    for w in WINDOWS:
        assert np.allclose(ctx[f"ctx_p3_{w}"], 0.5, atol=1e-5)  # edges too: only real pixels count


# ---- predict.load_model --------------------------------------------------


def test_load_model_sets_threads(model_dir, monkeypatch):
    monkeypatch.setenv("GBM_THREADS", "3")
    m = predict.load_model(model_dir / "model.pkl")
    assert set(m) == {"stage1", "stage2"}
    assert all(b.get_params()["n_jobs"] == 3 for g in m.values() for b in g.models)


# ---- mapping.train -----------------------------------------------------------


def test_train_stage2_sees_stage1_and_context(model_dir):
    m = predict.load_model(model_dir / "model.pkl")
    s1, s2 = set(m["stage1"].features), set(m["stage2"].features)
    assert s1 <= s2
    assert s2 - s1 == {"p1", "p2", "p3"} | {f"ctx_p{c}_{w}" for c in (1, 2, 3) for w in WINDOWS}


# ---- predict.probabilities ---------------------------------------------------


def test_probabilities_on_a_grid(world, model_dir, tmp_path):
    g = Grid(32610, 530_000.0, 5_560_000.0, 150, 140)
    proba, water = predict.probabilities(g, predict.load_model(model_dir / "model.pkl"), tmp_path)
    assert proba.shape == (150, 140, 3) and water.shape == (150, 140)
    assert np.isfinite(proba).all()
    assert np.allclose(proba.sum(-1), 1, atol=1e-4)
    assert set(np.unique(water)) == {0.0, 1.0}
    # It learnt slope: the classes mostly match the slope rule they were trained on.
    dtm = fake_mrdem(g, "dtm", None)
    slope = features.slope_aspect(dtm, RES)[0]
    inner = (slice(10, -10), slice(10, -10))
    agree = (predict.classes(proba, RES)[inner] == slope_class(slope)[inner]).mean()
    assert agree > 0.85


def test_probabilities_no_data(world, model_dir, tmp_path, monkeypatch):
    g = Grid(32610, 530_000.0, 5_560_000.0, 60, 60)
    hole = lambda grid, kind, out: np.where(np.arange(60)[:, None] < 20, np.nan, terrain(grid)).astype(np.float32)
    monkeypatch.setattr(predict, "fetch_mrdem", hole)
    proba, _ = predict.probabilities(g, predict.load_model(model_dir / "model.pkl"), tmp_path)
    assert np.isnan(proba[:20]).all() and np.isfinite(proba[20:]).all()
    assert (predict.classes(proba, RES)[:20] == 0).all()

    def nothing(grid, kind, out):
        assert kind == "dtm", "no point fetching more when there is no ground"
        return np.full(grid.shape, np.nan, np.float32)
    monkeypatch.setattr(predict, "fetch_mrdem", nothing)
    proba, water = predict.probabilities(g, predict.load_model(model_dir / "model.pkl"), tmp_path)
    assert np.isnan(proba).all() and not water.any()


# ---- mapping.chunks --------------------------------------------------------


def test_chunks_tile_the_box_exactly():
    s, w, n, e = 49.9, -123.3, 50.25, -122.8
    grids = mapping.chunks(s, w, n, e)
    assert {g.epsg for g in grids} == {32610}
    side = round(mapping.CHUNK_M / RES) + 2 * mapping.MG
    assert all(g.shape == (side, side) and g.res == RES for g in grids)
    # Cores: CHUNK_M squares on CHUNK_M multiples, no gaps and no overlaps.
    cores = {(g.x0 + mapping.MG * RES, g.y0 - mapping.MG * RES) for g in grids}
    assert len(cores) == len(grids)
    assert all(x % mapping.CHUNK_M == 0 and y % mapping.CHUNK_M == 0 for x, y in cores)
    xs, ys = sorted({x for x, _ in cores}), sorted({y for _, y in cores})
    assert len(cores) == len(xs) * len(ys)
    assert all(b - a == mapping.CHUNK_M for a, b in zip(xs, xs[1:]))
    assert all(b - a == mapping.CHUNK_M for a, b in zip(ys, ys[1:]))
    # The cores cover the box's corners.
    from pyproj import Transformer
    tx = Transformer.from_crs("EPSG:4326", "EPSG:32610", always_xy=True)
    cx, cy = tx.transform([w, w, e, e], [s, n, s, n])
    assert min(xs) <= min(cx) and max(xs) + mapping.CHUNK_M >= max(cx)
    assert min(ys) - mapping.CHUNK_M <= min(cy) and max(ys) >= max(cy)


def test_margin_is_whole_pixels_and_covers_the_widest_window():
    assert mapping.MG * RES >= mapping.MARGIN_M
    assert mapping.MG * RES - mapping.MARGIN_M < RES
    assert mapping.MG >= max(WINDOWS)  # windows are 2w px across, so w each side


def test_chunks_use_the_box_utm_zone():
    assert {g.epsg for g in mapping.chunks(51.3, -116.5, 51.5, -116.2)} == {32611}


# ---- mapping.predict_chunk -----------------------------------------------------


def small_chunk(x0=530_000.0, y0=5_560_000.0, core=60):
    side = core + 2 * mapping.MG
    return Grid(32610, x0 - mapping.MG * RES, y0 + mapping.MG * RES, side, side)


def test_predict_chunk_writes_the_core(world, model_dir, tmp_path):
    g = small_chunk(y0=5_557_800.0)  # takes in a lake strip (y 5,556,600-5,557,200)
    out = tmp_path / "c" / "chunk.tif"
    msg = mapping.predict_chunk(g, model_dir / "model.pkl", tmp_path / "work", out)
    assert msg.endswith(" px") and not out.with_suffix(".part.tif").exists()
    with rasterio.open(out) as ds:
        core = ds.read(1)
        assert ds.crs.to_epsg() == 32610 and ds.nodata == 0
        assert ds.transform.c == 530_000.0 and ds.transform.f == 5_557_800.0 and ds.transform.a == RES
    assert core.shape == (60, 60)
    # Same as the shared step: most likely class, water transparent.
    proba, water = predict.probabilities(g, predict.load_model(model_dir / "model.pkl"), tmp_path / "work")
    want = predict.classes(proba, RES)
    want[water > 0.5] = 0
    assert (core == want[mapping.MG:-mapping.MG, mapping.MG:-mapping.MG]).all()
    assert set(np.unique(core)) <= {0, 1, 2, 3} and (core == 0).any() and (core > 0).any()
    assert int(msg.split()[0]) == int((core > 0).sum())
    # Written once: a second run keeps it.
    assert mapping.predict_chunk(g, model_dir / "model.pkl", tmp_path / "work", out) == "cached"


def test_neighbouring_chunks_agree_at_the_seam(world, model_dir, tmp_path):
    """The margin means a pixel's class doesn't depend on which chunk it falls in."""
    a, b = small_chunk(530_000.0), small_chunk(530_000.0 + 60 * RES)
    big = small_chunk(530_000.0, core=120)
    big = Grid(32610, big.x0, big.y0, a.nrows, a.ncols + 60)
    m = model_dir / "model.pkl"
    for g, name in ((a, "a"), (b, "b"), (big, "big")):
        mapping.predict_chunk(g, m, tmp_path / "w", tmp_path / f"{name}.tif")
    read = lambda n: rasterio.open(tmp_path / f"{n}.tif").read(1)
    joined = np.hstack([read("a"), read("b")])
    assert (joined == read("big")).mean() > 0.99


# ---- mapping.predict and main ----------------------------------------------------


@pytest.mark.filterwarnings("ignore::rasterio.errors.NotGeoreferencedWarning")  # PNG tiles
@pytest.mark.skipif(not all(shutil.which(t) for t in ("gdalbuildvrt", "gdaldem", "gdal2tiles.py")),
                    reason="needs GDAL's command-line tools")
def test_predict_writes_xyz_tiles(world, model_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(mapping, "CHUNK_M", 3000)
    monkeypatch.setattr(mapping, "ZOOMS", "11-12")
    final = tmp_path / "final"
    shutil.copytree(model_dir, final)
    dest = tmp_path / "web"
    mapping.predict(final, dest, {"test": (50.10, -122.95, 50.13, -122.90)}, tmp_path / "work", workers=1)
    pngs = sorted(dest.rglob("*.png"))
    assert {p.relative_to(dest).parts[0] for p in pngs} == {"11", "12"}
    colours = set()
    for p in pngs:
        with rasterio.open(p) as ds:
            assert ds.count == 4
            im = ds.read().reshape(4, -1).T
        colours |= {tuple(c) for c in np.unique(im[im[:, 3] > 0][:, :3], axis=0)}
        assert set(np.unique(im[:, 3])) <= {0, 255}  # nearest neighbour: no blended edges
    assert colours and colours <= {(63, 174, 73), (31, 111, 209), (17, 17, 17)}
    # XYZ, not TMS: rows count from the north.
    import math
    lat, lon, z = 50.115, -122.925, 12
    tx = int((lon + 180) / 360 * 2 ** z)
    ty = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z)
    assert (dest / str(z) / str(tx) / f"{ty}.png").exists()
    assert not (dest / str(z) / str(tx) / f"{2 ** z - 1 - ty}.png").exists()


def test_main_parses_commands(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(mapping, "train", lambda *a: calls.append(("train", *a)))
    monkeypatch.setattr(mapping, "predict", lambda *a: calls.append(("predict", *a)))
    monkeypatch.setenv("ATES_DATASET", str(tmp_path / "d.npz"))
    monkeypatch.setenv("MAP_WORKERS", "5")
    mapping.main(["train", "out/x"])
    mapping.main(["predict", "out/x", "web", "a:49,-123,50,-122", "b:51,-117,51.5,-116"])
    assert calls[0] == ("train", tmp_path / "d.npz", mapping.Path("out/x"))
    _, md, dest, boxes, work, workers = calls[1]
    assert boxes == {"a": (49.0, -123.0, 50.0, -122.0), "b": (51.0, -117.0, 51.5, -116.0)}
    assert (dest, work, workers) == (mapping.Path("web"), tmp_path / "cache" / "map", 5)
    with pytest.raises(SystemExit):
        mapping.main(["nope", "x"])


# ---- external --------------------------------------------------------------------


def test_expert_classes():
    assert external.to_class([0, 1, 2, 3, 4]).tolist() == [1, 1, 2, 3, 3]
    assert external.to_class([-1, 0, 5]).dtype == np.uint8 and external.to_class([-1]).tolist() == [1]


def test_grid_around_puts_each_point_in_its_pixel():
    from pyproj import Transformer
    rng = np.random.default_rng(3)
    x = 550_000 + rng.uniform(0, 3000, 500)  # NAD83 UTM 11, near Bow Summit
    y = 5_725_000 + rng.uniform(0, 4000, 500)
    g, r, c = external.grid_around(x, y)
    assert g.epsg == 32611
    assert r.min() >= mapping.MG and c.min() >= mapping.MG
    assert r.max() < g.nrows - mapping.MG and c.max() < g.ncols - mapping.MG
    ux, uy = Transformer.from_crs(external.SRC_CRS, "EPSG:32611", always_xy=True).transform(x, y)
    cx, cy = g.centres(r, c)
    assert np.abs(cx - ux).max() <= RES / 2 + 1e-6 and np.abs(cy - uy).max() <= RES / 2 + 1e-6


def test_safety_and_macro():
    truth = np.array([3, 3, 3, 3, 2, 2, 1, 1])
    pred = np.array([3, 2, 1, 3, 1, 2, 1, 2])
    u3, u31, u2, o1 = external.safety(truth, pred)
    assert (u3, u31, u2, o1) == (0.5, 0.25, 0.5, 0.5)
    assert external.macro(truth, truth) == 1.0


class FakeResponse(io.BytesIO):
    pass


def test_fetch_lists_then_downloads_once(tmp_path, monkeypatch):
    seen = []

    def urlopen(req):
        seen.append((req.full_url, req.get_header("User-agent")))
        if req.full_url == external.OSF_FOLDER:
            return FakeResponse(json.dumps({"data": [
                {"attributes": {"name": f}, "links": {"download": f"https://osf.example/{i}"}}
                for i, f in enumerate(external.FILES.values())]}).encode())
        return FakeResponse(b"rdata " + req.full_url.encode())
    monkeypatch.setattr(external.urllib.request, "urlopen", urlopen)
    paths = external.fetch(tmp_path)
    assert {p.name for p in paths.values()} == set(external.FILES.values())
    assert paths["Bow Summit"].read_bytes() == b"rdata https://osf.example/0"
    assert all(ua == external.UA for _, ua in seen) and len(seen) == 3
    external.fetch(tmp_path)
    assert len(seen) == 3  # cached: no network


def test_external_main_table(world, model_dir, tmp_path, monkeypatch, capsys):
    """The report on a made-up expert area with the synthetic world's ground."""
    rng = np.random.default_rng(4)
    n = 400
    x = 560_000 + rng.uniform(0, 2000, n)
    y = 5_700_000 + rng.uniform(0, 2000, n)
    truth = rng.integers(1, 4, n).astype(np.uint8)
    experts = [truth.copy(), truth.copy(), np.where(rng.random(n) < 0.2, 2, truth).astype(np.uint8)]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(external, "fetch", lambda d: {"Test area": tmp_path / "t.RData"})
    monkeypatch.setattr(external, "load", lambda p: (x, y, truth, experts, truth))
    monkeypatch.setattr(external, "probabilities", predict.probabilities)
    external.main([str(model_dir / "model.pkl")])
    out = capsys.readouterr().out.splitlines()
    rows = [l for l in out if l.startswith("| Test area")]
    assert len(rows) == 2 + len(external.SETTINGS)
    auto = next(l for l in rows if "AutoATES" in l).split("|")
    assert auto[3].strip() == "1.000"  # AutoATES here is the consensus itself
    assert any("weighted up + 60 m complex buffer (map)" in l for l in rows)


def test_train_stage2_learns_from_out_of_fold_predictions(model_dir, monkeypatch):
    """Each pixel's p1-p3 in stage 2's training data come from the fold model
    that did not train on it, as in `stack`."""
    monkeypatch.setattr(GBM, "params", dict(GBM.params, n_estimators=30, min_child_samples=20, n_jobs=2))
    fits = []
    real_fit = GBM.fit

    def spy(self, X, y):
        fits.append((self, {k: np.array(v) for k, v in X.items()}, np.array(y)))
        return real_fit(self, X, y)
    monkeypatch.setattr(GBM, "fit", spy)
    d = model_dir.parent
    mapping.train(d / "dataset.npz", d / "spy")
    folds = pickle.loads((d / "folds-knndm-5-1000.pkl").read_bytes())
    data = np.load(d / "dataset.npz")
    X = {k[2:]: data[k] for k in data.files if k.startswith("f_")}
    assert len(fits) == folds.k + 2  # a model per fold, then stage 2, then stage 1
    fold_models, (_, X2, y2), (_, X1, _) = fits[:folds.k], fits[folds.k], fits[folds.k + 1]
    assert len(y2) == len(data["y"]) and len(X1["slope"]) == len(data["y"])
    for (m, Xtr, _), (k, tr, test) in zip(fold_models, folds.splits(data["xy"])):
        assert len(Xtr["slope"]) == tr.sum() and not (tr & test).any()
        want = m.predict_proba({n: v[test] for n, v in X.items()})
        got = np.column_stack([X2[f"p{c}"][test] for c in (1, 2, 3)])
        assert np.allclose(got, want, atol=1e-6), k
