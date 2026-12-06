"""Run: pytest tests/test_artifacts.py   (works already)"""

import pytest

from speedmap import artifacts, config


def test_save_and_load_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ARTIFACTS_MODELS", tmp_path)
    artifacts.save_model({"weights": [1, 2, 3]}, "dummy", metrics={"mae": 1.5})
    obj, meta = artifacts.load_model("dummy")
    assert obj == {"weights": [1, 2, 3]}
    assert meta["metrics"]["mae"] == 1.5
    assert len(artifacts.list_runs("dummy")) == 1


def test_unreadable_artifact_reports_actual_location_and_cause(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ARTIFACTS_MODELS", tmp_path / "artifacts" / "models")
    run = artifacts.save_model({"weights": [1]}, "regional")

    def invalid_snapshot(path):
        assert path == run / "model.joblib"
        raise RuntimeError("input stream corrupted")

    monkeypatch.setattr(artifacts.joblib, "load", invalid_snapshot)
    with pytest.raises(ValueError) as error:
        artifacts.load_model("regional")
    assert str(run / "model.joblib") in str(error.value)
    assert "input stream corrupted" in str(error.value)
    assert "not a missing models directory" in str(error.value)
    assert isinstance(error.value.__cause__, RuntimeError)


def test_missing_artifact_remains_a_file_not_found_error(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ARTIFACTS_MODELS", tmp_path)
    with pytest.raises(FileNotFoundError):
        artifacts.load_model("regional", "missing-run")
