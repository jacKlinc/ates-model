"""CHMv2 tiling, per-pixel summaries, the fetcher (gdalwarp faked) and the
features built from it."""
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from ates_model import canopy, features
from ates_model.grid import Grid


def test_quadkey_quadrants():
    assert canopy.quadkey(0.1, 0.1, 1) == "1"     # north-east
    assert canopy.quadkey(-0.1, 0.1, 1) == "0"    # north-west
    assert canopy.quadkey(-0.1, -0.1, 1) == "2"   # south-west
    assert canopy.quadkey(0.1, -0.1, 1) == "3"    # south-east
    assert len(canopy.quadkey(-123.0, 50.0)) == canopy.ZOOM


def test_tiles_for_covers_the_corners_and_nothing_twice():
    w, s, e, n = -123.4, 49.9, -122.6, 50.3
    keys = canopy.tiles_for(w, s, e, n)
    assert len(keys) == len(set(keys))
    for lon in (w, e):
        for lat in (s, n):
            assert canopy.quadkey(lon, lat) in keys
    assert canopy.tiles_for(-123.0, 50.0, -123.0, 50.0) == [canopy.quadkey(-123.0, 50.0)]


def test_summarise_per_block():
    k = 6
    h = np.zeros((2 * k, 3 * k), np.float32)
    h[:k, :k] = 20            # block (0, 0): all trees
    h[:k, k:2 * k:2] = 10     # block (0, 1): half trees, half open
    s = canopy.summarise(h, k)
    assert s["mean"].shape == (2, 3)
    assert s["cover"][0, 0] == 1 and s["gap"][0, 0] == 0 and s["std"][0, 0] == 0
    assert s["cover"][0, 1] == 0.5 and s["gap"][0, 1] == 0.5 and s["mean"][0, 1] == 5
    assert s["p90"][0, 1] == 10
    assert s["mean"][1, 2] == 0 and s["gap"][1, 2] == 1


def test_fetch_chm_warps_once_summarises_and_caches(tmp_path, monkeypatch):
    g = Grid(32610, 500_000.0, 5_550_000.0, 4, 5)
    calls = []

    def gdalwarp(cmd, check, env, **kw):
        calls.append(cmd)
        x0, y1, x1, y0 = (float(v) for v in cmd[cmd.index("-te") + 1:cmd.index("-te") + 5])
        res = float(cmd[cmd.index("-tr") + 1])
        w, h = round((x1 - x0) / res), round((y0 - y1) / res)
        a = np.full((h, w), 12, np.uint8)
        a[:, : w // 2] = 255   # west half: no data (water)
        with rasterio.open(cmd[-1], "w", driver="GTiff", height=h, width=w, count=1, dtype="uint8",
                           crs=cmd[cmd.index("-t_srs") + 1], transform=from_origin(x0, y0, res, res)) as ds:
            ds.write(a, 1)

    monkeypatch.setattr(canopy.subprocess, "run", gdalwarp)
    out = tmp_path / "chm.tif"
    s = canopy.fetch_chm(g, out)
    assert set(s) == set(canopy.STATS) and s["mean"].shape == g.shape
    assert (s["mean"][:, 0] == 0).all() and (s["gap"][:, 0] == 1).all()   # no data counts as open ground
    assert (s["mean"][:, -1] == 12).all() and (s["cover"][:, -1] == 1).all()
    assert float(calls[0][calls[0].index("-tr") + 1]) == canopy.SUB_M
    assert any("dinov3_global_chm_v2_ml3/chm/" in c for c in calls[0])
    assert not out.with_suffix(".fine.tif").exists()
    canopy.fetch_chm(g, out)
    assert len(calls) == 1
    with pytest.raises(ValueError):
        canopy.fetch_chm(Grid(32610, 500_000.0, 5_550_000.0, 5, 5), out)


def chm_like(z):
    h = np.where(np.arange(z.shape[1])[None, :] < z.shape[1] // 2, 20.0, 0.0).repeat(z.shape[0], 0).astype(np.float32)
    return {"mean": h, "p90": h, "cover": (h >= 5).astype(np.float32), "gap": (h < 2).astype(np.float32),
            "std": np.zeros_like(h)}


def test_features_add_and_replace_chm():
    z = np.add.outer(np.arange(40.0), np.arange(40.0)).astype(np.float32) * 20
    dsm = z.copy()  # DSM - DTM: no trees anywhere
    chm = chm_like(z)
    base = features.compute(z, dsm, 30.0)
    add = features.compute(z, dsm, 30.0, chm=chm, chm_mode="add")
    rep = features.compute(z, dsm, 30.0, chm=chm, chm_mode="replace")
    new = {"chm_mean", "chm_p90", "chm_cover", "chm_gap", "chm_std", "chm_cover_90", "chm_cover_210",
           "chm_cover_450", "chm_gap_210"}
    assert set(add) == set(base) | new and set(rep) == set(add)
    # add keeps the DSM - DTM canopy; replace takes canopy and tree cover from CHMv2.
    assert np.array_equal(add["canopy_h"], base["canopy_h"]) and np.array_equal(add["release"], base["release"])
    assert np.array_equal(rep["canopy_h"], chm["mean"])
    assert rep["cover_90"][:, :10].min() == 1 and base["cover_90"].max() == 0
    # Trees stop release areas on the forested half only.
    assert rep["release"][:, :15].sum() == 0 and rep["release"].sum() <= base["release"].sum()
