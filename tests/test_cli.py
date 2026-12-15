"""python -m ates_model: evaluate, the AutoATES comparison and argument handling."""
import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from ates_model import __main__ as cli
from ates_model import grid
from ates_model.models import GBM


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


def test_evaluate_writes_scores_for_every_model_and_fold(built, pipeline_world, tmp_path):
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
    monkeypatch.setattr(cli.dataset, "build", lambda *a: calls.__setitem__("build", a))
    monkeypatch.setattr(cli, "evaluate", lambda *a: calls.__setitem__("evaluate", a))
    cli.main(["build", "--data", str(tmp_path), "--out", str(tmp_path / "t.npz"), "--stride", "3", "--workers", "2"])
    assert calls["build"] == (tmp_path, Path("data/cache"), tmp_path / "t.npz", 3, 2, ())
    cli.main(["build", "--data", str(tmp_path), "--extras", "runout"])
    assert calls["build"][5] == ("runout",)
    cli.main(["evaluate", "--dataset", str(tmp_path / "t.npz"), "-k", "4", "--folds", "areas", "--no-cross",
              "--models", "gbm", "--autoates"])
    a = calls["evaluate"]
    assert a[0] == tmp_path / "t.npz" and a[2] == 4 and a[4] == ["gbm"] and a[6] == ["areas"] and a[7] is False
    monkeypatch.delenv("ATES_DATA", raising=False)
    with pytest.raises(SystemExit):
        cli.main(["build"])
