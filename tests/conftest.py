"""Fixtures shared by the pipeline tests (test_dataset, test_cli, test_stack,
test_smooth): one synthetic training table, built once per session."""
import pytest

from ates_model import dataset
from ates_model.labels import load_areas

from synthetic import AREAS, FAILING_AREA, patch_world, write_data


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """dataset.build over three good areas and one whose elevation fetch fails:
    (root folder, KMZ folder, table path)."""
    mp = pytest.MonkeyPatch()
    patch_world(mp)
    root = tmp_path_factory.mktemp("pipeline")
    data = write_data(root / "ates", AREAS + [(FAILING_AREA, 50.0, -106.0)])
    out = root / "data" / "dataset.npz"
    dataset.build(data, root / "cache", out, stride=2, workers=1)
    yield root, data, out
    mp.undo()


@pytest.fixture
def pipeline_world(monkeypatch):
    """The synthetic fetchers, in-process pool and small LightGBM, for one test."""
    patch_world(monkeypatch)


@pytest.fixture
def kmz_area(tmp_path):
    """One synthetic area read back from its KMZ."""
    return load_areas(write_data(tmp_path / "a", AREAS[:1]))[0]
