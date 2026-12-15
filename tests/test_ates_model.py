"""Unit tests on synthetic terrain and labels. No Avalanche Canada data needed."""
import io
import zipfile

import numpy as np
import pytest

from ates_model import drainage, folds
from ates_model.evaluate import confusion, scores
from ates_model.grid import Grid, burn_labels, utm_epsg
from ates_model.labels import Area, read_kmz, region_of
from ates_model.models import SlopeLookup, SlopeRule

KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Test Basin</name>
<Placemark><styleUrl>#area_styles</styleUrl><Polygon><outerBoundaryIs><LinearRing><coordinates>
-123.00,50.00,0 -122.98,50.00,0 -122.98,50.02,0 -123.00,50.02,0 -123.00,50.00,0
</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
<Placemark><styleUrl>#zone_green_style</styleUrl><Polygon><outerBoundaryIs><LinearRing><coordinates>
-123.00,50.00 -122.99,50.00 -122.99,50.02 -123.00,50.02 -123.00,50.00
</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
<Placemark><styleUrl>#zone_black_style</styleUrl><Polygon><outerBoundaryIs><LinearRing><coordinates>
-122.99,50.00 -122.98,50.00 -122.98,50.02 -122.99,50.02 -122.99,50.00
</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
<Placemark><styleUrl>#decision_point_styles</styleUrl><Point><coordinates>-122.99,50.01</coordinates></Point></Placemark>
</Document></kml>"""


@pytest.fixture
def kmz(tmp_path):
    p = tmp_path / "1.kmz"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("doc.kml", KML)
    return p


def test_read_kmz(kmz):
    a = read_kmz(kmz, 1)
    assert a.name == "Test Basin"
    assert a.region == "sea-to-sky"
    assert [c for c, _ in a.zones] == [1, 3]
    assert len(a.outline) == 1
    assert a.bounds() == pytest.approx((-123.0, 50.0, -122.98, 50.02))


def test_regions():
    assert region_of(50.1, -123.0) == "sea-to-sky"
    assert region_of(51.4, -116.2) == "rockies"
    assert region_of(51.35, -117.17) == "east-columbias"  # Gorman, just west of the parks
    assert region_of(49.3, -117.9) == "elsewhere"


def test_burn_labels(kmz):
    a = read_kmz(kmz, 1)
    epsg = utm_epsg(-122.99, 50.01)
    assert epsg == 32610
    from pyproj import Transformer
    x, y = Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True).transform(-123.0, 50.02)
    g = Grid(epsg, x, y, 74, 48)  # about 2.2 km by 1.4 km
    lab = burn_labels(a, g)
    assert set(np.unique(lab)) <= {0, 1, 3}
    # West half simple, east half complex.
    assert lab[37, 5] == 1 and lab[37, 40] == 3


def two_valleys(n=60):
    """Two V-shaped valleys side by side, each draining south off the grid."""
    r, c = np.mgrid[0:n, 0:n].astype(float)
    across = np.abs((c % (n // 2)) - n / 4)  # distance from each valley's floor
    return (100 * across + 5 * (n - r)).astype(np.float32)


def test_flow_order_and_accumulation():
    z = two_valleys()
    recv, order = drainage.flow(z)
    assert order.size == z.size
    pos = np.empty(z.size, int)
    pos[order] = np.arange(order.size)
    has = recv >= 0
    assert (pos[recv[has]] < pos[has]).all(), "every cell comes after its receiver"
    acc = drainage.accumulation(recv, order)
    assert acc.sum() >= z.size
    assert acc.max() > z.size / 4, "each valley floor collects a large share"


def test_flow_fills_pits():
    z = np.full((20, 20), 50.0, np.float32)
    z[10, 10] = 0.0  # a pit
    recv, order = drainage.flow(z)
    assert recv[10 * 20 + 10] >= 0, "a pit drains somewhere"


def test_basins_split_valleys():
    z = two_valleys()
    b = drainage.basins(z, res=30.0, min_area_m2=30 * 30 * 200)
    assert (b >= 0).all()
    # The two valley floors near the outlet are in different basins.
    n = z.shape[0]
    assert b[n - 3, n // 4] != b[n - 3, 3 * n // 4]
    assert np.unique(b).size >= 2


def test_buffered_train():
    xy = np.column_stack([np.arange(10) * 100.0, np.zeros(10)])
    test = np.zeros(10, bool)
    test[5] = True
    train = folds.buffered_train(xy, test, 150.0)
    assert not train[4] and not train[5] and not train[6]
    assert train[3] and train[7]


def clustered_points(rng, clusters=20, per=200, spread=500.0, span=200_000.0):
    centres = rng.uniform(0, span, (clusters, 2))
    xy = np.concatenate([c + rng.normal(0, spread, (per, 2)) for c in centres])
    # Each cluster split into four blocks by quadrant.
    cl = np.repeat(np.arange(clusters), per)
    quad = (xy[:, 0] > centres[cl, 0]).astype(int) * 2 + (xy[:, 1] > centres[cl, 1])
    return xy, cl, cl * 4 + quad


def test_knndm_coarse_when_map_is_far():
    rng = np.random.default_rng(1)
    xy, cl, block = clustered_points(rng)
    pred = rng.uniform(0, 200_000, (2000, 2))  # most of the map is far from any label
    f = folds.knndm(xy, block, pred, k=5, buffer_m=0)
    # Holding out whole clusters or more: test pixels end up km from training.
    assert np.median(f.cv_nnd) > 5000
    for c in range(20):
        assert np.unique(f.fold[cl == c]).size == 1


def test_knndm_fine_when_map_is_near():
    rng = np.random.default_rng(2)
    xy, cl, block = clustered_points(rng)
    pred = xy[rng.choice(len(xy), 2000)] + rng.normal(0, 50, (2000, 2))  # the map sits on the labels
    f = folds.knndm(xy, block, pred, k=5, buffer_m=0)
    assert np.median(f.cv_nnd) < 2000
    assert f.clusters > 20


def test_area_folds_keep_areas_whole():
    rng = np.random.default_rng(3)
    xy, cl, _ = clustered_points(rng)
    f = folds.area_folds(cl, xy, xy, k=5, buffer_m=0)
    for c in range(20):
        assert np.unique(f.fold[cl == c]).size == 1
    assert set(np.unique(f.fold)) == set(range(5))


def test_scores():
    truth = np.array([1, 1, 2, 2, 3, 3, 0])
    pred = np.array([1, 2, 2, 2, 3, 1, 3])
    m = confusion(truth, pred)
    assert m.sum() == 6  # the unlabelled pixel is ignored
    s = scores(m)
    assert s["per_class"]["challenging"]["recall"] == 1.0
    assert s["per_class"]["simple"]["precision"] == 0.5
    assert s["accuracy"] == pytest.approx(4 / 6)
    assert s["macro_f1"] == pytest.approx(np.mean([0.5, 0.8, 2 / 3]))


def test_slope_models():
    X = {"slope": np.array([10.0, 30.0, 40.0, 50.0])}
    assert SlopeRule().predict(X).tolist() == [1, 2, 3, 3]
    slope = np.concatenate([np.full(50, 12.0), np.full(50, 22.0), np.full(50, 33.0)])
    y = np.repeat([1, 2, 3], 50).astype(np.uint8)
    m = SlopeLookup().fit({"slope": slope}, y)
    assert m.predict({"slope": np.array([12.5, 22.2, 33.9, 60.0, 0.0])}).tolist() == [1, 2, 3, 3, 1]


def test_overhead_alpha_falls_with_distance():
    # A 45-degree face above a long flat runout, draining south.
    # A gentle valley across it (2 m per column) keeps the flow in the
    # middle column; on a perfectly flat plane it drifts to the grid edge.
    n, w = 60, 21
    r, c = np.mgrid[0:n, 0:w].astype(np.float32)
    z = np.where(r < 20, (20 - r) * 30.0 + 100, 100 - (r - 20) * 0.5) + 2 * np.abs(c - w // 2)
    z = z.astype(np.float32)
    from ates_model import features
    f = features.compute(z, z, 30.0)
    col = w // 2
    assert f["release"][5, col] == 1  # the face is open and steep
    alpha = f["alpha"][:, col]
    assert alpha[25] > alpha[40] > 0, "alpha drops along the runout"
    assert f["release_above"][45, col] > 0
    assert f["path_len"][40, col] > f["path_len"][25, col]


def test_gbm_learns_a_threshold():
    from ates_model.models import GBM
    rng = np.random.default_rng(0)
    X = {"slope": rng.uniform(0, 60, 3000).astype(np.float32), "noise": rng.normal(size=3000).astype(np.float32)}
    y = np.where(X["slope"] < 20, 1, np.where(X["slope"] < 40, 2, 3)).astype(np.uint8)
    m = GBM()
    m.params = dict(m.params, n_estimators=50, min_child_samples=20)
    p = m.fit(X, y).predict(X)
    assert (p == y).mean() > 0.97


def test_stack_context_averages_only_predicted_neighbours():
    from ates_model.stack import context
    # A 1 x 3 strip of pixels 60 m apart in one area; the middle has no prediction.
    xy = np.array([[0.0, 0.0], [0.0, 60.0], [0.0, 120.0]])
    proba = np.array([[1, 0, 0], [0, 0, 0], [0, 0, 1]], np.float32)
    have = np.array([True, False, True])
    ctx = context(proba, have, xy, np.zeros(3, int))
    # The 5-cell window covers all three; the two predicted ones average.
    assert np.allclose([ctx["ctx_p1_5"][0], ctx["ctx_p3_5"][0]], [0.5, 0.5])
    assert np.isnan(ctx["ctx_p1_5"][1])  # pixels without a prediction get none


def test_gbm_always_returns_three_classes():
    """A training fold without one class still gives (n, 3), in class order."""
    from ates_model.models import GBM
    rng = np.random.default_rng(0)
    X = {"slope": rng.uniform(0, 60, 2000).astype(np.float32)}
    y = np.where(X["slope"] < 30, 1, 3).astype(np.uint8)  # no class 2
    m = GBM()
    m.params = dict(m.params, n_estimators=30, min_child_samples=20)
    p = m.fit(X, y).predict_proba({"slope": np.array([5.0, 55.0], np.float32)})
    assert p.shape == (2, 3) and np.allclose(p[:, 1], 0) and np.allclose(p.sum(1), 1)
    assert m.predict({"slope": np.array([5.0, 55.0], np.float32)}).tolist() == [1, 3]


# --- research store -------------------------------------------------------

def test_research_store_is_valid():
    from ates_model import papers
    assert papers.check() == []


def test_research_index_is_current():
    from ates_model import papers
    assert (papers.ROOT / "INDEX.md").read_text() == papers.index(), "run: python -m ates_model.papers index"


def test_research_check_catches_bad_tags_and_links(tmp_path):
    from ates_model import papers
    (tmp_path / "papers").mkdir()
    (tmp_path / "tags.toml").write_text('[tags]\nates = "x"\n')
    (tmp_path / "papers" / "a2020.toml").write_text(
        'key = "a2020"\ntitle = "T"\nauthors = ["A, B"]\nyear = 2020\ntags = ["ates", "nope"]\nsummary = "s"\n'
        '\n[[links]]\nto = "missing"\nrel = "likes"\n')
    problems = papers.check(tmp_path)
    assert any("unknown tag 'nope'" in p for p in problems)
    assert any("unknown paper 'missing'" in p for p in problems)
    assert any("unknown relation 'likes'" in p for p in problems)


def test_research_text_licence_routing(tmp_path):
    from ates_model import papers
    assert papers.text_path("k", "https://creativecommons.org/licenses/by/4.0/", tmp_path).parent.name == "fulltext"
    assert papers.text_path("k", "http://arxiv.org/licenses/nonexclusive-distrib/1.0/", tmp_path).parent.name == "fulltext-private"
    assert papers.text_path("k", "", tmp_path).parent.name == "fulltext-private"


def test_research_clean_marks_headings_and_drops_noise():
    from ates_model import papers
    raw = ("Header\n\n2\n\n2.1\n\nInput data\n\nThe DEM is con-\nverted here.\n\nHeader\n\n"
           "3 Results\n\nHeader\n\nHeader\n\n1 Dept of Geography, SFU, Canada\n")
    out = papers.clean(raw)
    assert "## 2.1 Input data" in out and "## 3 Results" in out
    assert "converted here." in out and "Header" not in out
    assert "## 1 Dept" not in out


def test_research_private_text_is_ignored_by_git():
    import subprocess
    r = subprocess.run(["git", "check-ignore", "-q", "research/fulltext-private/x.md"], cwd=__import__("pathlib").Path(__file__).parent.parent)
    assert r.returncode == 0


def test_research_fetch_tells_arxiv_from_doi():
    from ates_model import papers
    assert papers.ARXIV.match("2603.06382").group(1) == "2603.06382"
    assert papers.ARXIV.match("arXiv:2304.07213v3").group(1) == "2304.07213"
    assert papers.ARXIV.match("10.5194/nhess-24-947-2024") is None
