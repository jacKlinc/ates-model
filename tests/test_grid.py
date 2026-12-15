"""grid: grids for areas and the elevation and land-cover fetchers, with gdalwarp faked."""
import numpy as np
import pytest

from ates_model import grid

from synthetic import fake_gdalwarp


def test_grid_for_covers_the_area_with_margin(kmz_area):
    g = grid.grid_for(kmz_area)
    assert g.epsg == 32610 and g.res == grid.RES
    assert g.x0 % grid.RES == 0 and g.y0 % grid.RES == 0
    from pyproj import Transformer
    w, s, e, n = kmz_area.bounds()
    x, y = Transformer.from_crs("EPSG:4326", g.crs, always_xy=True).transform([w, e], [s, n])
    assert g.x0 <= min(x) - grid.MARGIN_M + grid.RES and g.x0 + g.ncols * g.res >= max(x) + grid.MARGIN_M - grid.RES
    assert g.y0 >= max(y) + grid.MARGIN_M - grid.RES and g.y0 - g.nrows * g.res <= min(y) - grid.MARGIN_M + grid.RES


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
