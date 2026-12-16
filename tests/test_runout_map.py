"""runout_map: release and runout classes over chunks, as XYZ tiles, on
synthetic terrain. Flow-Py is faked (test_runout.py runs the real port)."""
import math

import numpy as np
import pytest
import rasterio

from ates_model import mapping, runout, runout_map
from ates_model.grid import Grid

from synthetic import fake_mrdem  # noqa: F401


def fake_flowpy(z, release, res, workers):
    """Every cell within 3 cells downhill-ish of a release cell is reached."""
    from scipy.ndimage import binary_dilation
    reached = binary_dilation(release, iterations=3).astype(np.float32)
    return {"zdelta": reached * 5, "flux": reached, "count": reached * 2,
            "fp_angle": reached * 30, "fp_distance": reached * 90}


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setattr(runout_map, "fetch_mrdem", fake_mrdem)
    monkeypatch.setattr(runout, "run_flowpy", fake_flowpy)


def test_classify_release_wins_and_no_data_is_clear():
    f = {"pra": np.array([[1, 0, 0, 1]], np.float32), "fp_count": np.array([[1, 1, 0, 1]], np.float32)}
    ok = np.array([[True, True, True, False]])
    assert runout_map.classify(f, ok).tolist() == [[1, 2, 0, 0]]


def test_runout_chunk_writes_the_core(world, tmp_path):
    g = Grid(32610, 500_000.0, 5_550_000.0, 2 * mapping.MG + 100, 2 * mapping.MG + 100)
    out = tmp_path / "c.tif"
    msg = runout_map.runout_chunk(g, tmp_path / "work", out)
    assert "release" in msg
    with rasterio.open(out) as ds:
        a = ds.read(1)
        assert a.shape == (100, 100)
        assert ds.transform.c == g.x0 + mapping.MG * g.res
    assert set(np.unique(a)) == {0, 1, 2}
    assert runout_map.runout_chunk(g, tmp_path / "work", out) == "cached"


def test_runout_chunk_off_the_dem(monkeypatch, tmp_path):
    monkeypatch.setattr(runout_map, "fetch_mrdem", lambda g, k, o: np.full(g.shape, np.nan, np.float32))
    monkeypatch.setattr(runout, "run_flowpy", lambda *a: pytest.fail("no ground, no Flow-Py"))
    g = Grid(32610, 500_000.0, 5_550_000.0, 2 * mapping.MG + 10, 2 * mapping.MG + 10)
    runout_map.runout_chunk(g, tmp_path, tmp_path / "c.tif")
    with rasterio.open(tmp_path / "c.tif") as ds:
        assert not ds.read(1).any()


def test_build_writes_xyz_tiles(world, tmp_path, monkeypatch):
    monkeypatch.setattr(mapping, "CHUNK_M", 3000)
    monkeypatch.setattr(mapping, "ZOOMS", "11-12")
    dest = tmp_path / "web"
    runout_map.build(tmp_path / "out", dest, {"test": (50.10, -122.95, 50.13, -122.90)}, tmp_path / "work", workers=1)
    pngs = sorted(dest.rglob("*.png"))
    assert {p.relative_to(dest).parts[0] for p in pngs} == {"11", "12"}
    colours = set()
    for p in pngs:
        with rasterio.open(p) as ds:
            im = ds.read().reshape(4, -1).T
        colours |= {tuple(c) for c in np.unique(im[im[:, 3] > 0][:, :3], axis=0)}
    assert colours == {(165, 15, 40), (245, 150, 120)}
    lat, lon, z = 50.115, -122.925, 12
    tx = int((lon + 180) / 360 * 2 ** z)
    ty = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z)
    assert (dest / str(z) / str(tx) / f"{ty}.png").exists()


def test_main_needs_boxes():
    with pytest.raises(SystemExit):
        runout_map.main(["out", "dest"])
