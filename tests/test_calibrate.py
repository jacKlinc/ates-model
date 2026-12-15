"""calibrate: per-class weights tuned for macro F1 without peeking."""
import numpy as np

from ates_model import calibrate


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
