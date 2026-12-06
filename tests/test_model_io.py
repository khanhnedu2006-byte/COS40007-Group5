"""Cross-platform RNG recovery must preserve trained trees, predictions and files."""

import joblib
import numpy as np
import pytest

from speedmap import artifacts, config


@pytest.mark.parametrize("compression", [0, 3])
def test_cross_platform_snapshot_preserves_predictions(tmp_path, monkeypatch, compression):
    xgb = pytest.importorskip("xgboost")
    monkeypatch.setattr(config, "ARTIFACTS_MODELS", tmp_path / "artifacts" / "models")
    x = np.array([[0., 1.], [1., 2.], [2., 3.], [3., 4.]])
    model = xgb.XGBRegressor(n_estimators=4, max_depth=2, random_state=42).fit(x, [1., 3., 5., 7.])
    expected = model.predict(x)
    original_trees = bytes(model.get_booster().save_raw(raw_format="json"))
    getstate = xgb.Booster.__getstate__
    setstate = xgb.Booster.__setstate__

    def foreign_rng_state(self):
        state = getstate(self)
        data = bytes(state["handle"])
        key = b"L" + (9).to_bytes(8, "big") + b"rng_state"
        offset = data.index(key) + len(key)
        length = int.from_bytes(data[offset + 2:offset + 10], "big")
        foreign = b"incompatible platform RNG"
        state["handle"] = bytearray(
            data[:offset] + b"SL" + len(foreign).to_bytes(8, "big")
            + foreign + data[offset + 10 + length:]
        )
        return state

    run = artifacts.save_model({"model": model}, "regional")
    artifact = run / "model.joblib"
    with monkeypatch.context() as patch:
        patch.setattr(xgb.Booster, "__getstate__", foreign_rng_state)
        joblib.dump({"model": model}, artifact, compress=compression)
    original_file = artifact.read_bytes()
    with pytest.raises(xgb.core.XGBoostError, match="input stream corrupted"):
        joblib.load(artifact)
    restored, _ = artifacts.load_model("regional")
    np.testing.assert_array_equal(restored["model"].predict(x), expected)
    assert bytes(restored["model"].get_booster().save_raw(raw_format="json")) == original_trees
    assert artifact.read_bytes() == original_file
    assert xgb.Booster.__setstate__ is setstate


def test_unknown_or_truncated_rng_format_is_not_repaired():
    pytest.importorskip("xgboost")
    from speedmap.model_io import _local_rng_snapshot

    with pytest.raises(ValueError, match="exactly one"):
        _local_rng_snapshot({"handle": b"invalid snapshot"}, None)
