"""dataset: building the training table from KMZs, elevation and land cover."""
import json

import numpy as np
import pytest

from ates_model import dataset, grid
from ates_model.labels import load_areas

from synthetic import FAILING_AREA, patch_world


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
