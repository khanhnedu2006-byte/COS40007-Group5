"""XGBoost model, spatial calibration, and regional integration."""

import json

import joblib
import numpy as np
import pandas as pd
import pytest

from speedmap import config
from speedmap.evaluation.cv import evaluate_baselines, split_calibration
from speedmap.evaluation.metrics import coverage
from speedmap.models.baselines import KNNBaseline, RandomForestBaseline
from speedmap.models.conformal import ConformalInterval
from speedmap.models.xgboost_model import XGBoostOnly
from tests.test_regional_training import tile_rows


def test_xgboost_fit_predict_and_serialize(tmp_path):
    rows = tile_rows().reset_index(drop=True)
    rows[config.CONTEXT_FEATURES] = np.nan
    model = XGBoostOnly(n_estimators=5, max_depth=2, n_jobs=1).fit(
        rows, rows.download_mbps, rows.sample_weight
    )
    predictions = model.predict(rows)
    assert predictions.shape == (len(rows),)
    assert np.isfinite(predictions).all() and (predictions >= 0).all()
    path = tmp_path / "XGBoostOnly.joblib"
    joblib.dump(model, path)
    np.testing.assert_allclose(joblib.load(path).predict(rows), predictions)
    assert model.columns == list(config.FEATURE_COLUMNS)
    with pytest.raises(ValueError, match="infinity"):
        XGBoostOnly().fit(rows.assign(center_km=np.inf), rows.download_mbps)


def test_conformal_finite_sample_rank_and_validation():
    interval = ConformalInterval(0.8).calibrate(np.arange(1, 10), np.zeros(9))
    assert interval.q == 8
    low, high = interval.interval(np.array([2.0, 10.0]))
    np.testing.assert_equal(low, [0, 2])
    np.testing.assert_equal(high, [10, 18])
    assert coverage(np.array([0, 18]), low, high) == 1
    with pytest.raises(ValueError, match="enough"):
        ConformalInterval(0.8).calibrate([1], [0])
    with pytest.raises(ValueError, match="Calibrate"):
        ConformalInterval().interval([1])


def test_calibration_and_oof_are_block_separated():
    rows = tile_rows().reset_index(drop=True)
    fit, cal = split_calibration(
        np.arange(len(rows)), rows.block_id.to_numpy(), share=0.34
    )
    assert set(rows.iloc[fit].block_id).isdisjoint(rows.iloc[cal].block_id)
    _, oof, summary = evaluate_baselines(
        rows,
        n_folds=3,
        model_factories={
            "knn": lambda: KNNBaseline(2),
            "random_forest": lambda: RandomForestBaseline(n_estimators=2),
            "xgboost_only": lambda: XGBoostOnly(n_estimators=2, max_depth=2, n_jobs=1),
        },
    )
    assert oof.filter(like="_prediction_mbps").notna().all().all()
    assert set(summary.model) == {"knn", "random_forest", "xgboost_only"}


def test_regional_training_saves_a_reloadable_winner(tmp_path, monkeypatch):
    from speedmap import training
    from speedmap.artifacts import load_model

    rows = tile_rows().reset_index(drop=True)
    for name, path in {
        "ROOT": tmp_path,
        "ARTIFACTS_MODELS": tmp_path / "models",
        "ARTIFACTS_REPORTS": tmp_path / "reports",
        "TILES_FILE": tmp_path / "tiles.csv",
    }.items():
        monkeypatch.setattr(config, name, path)
    for name in [
        "OOKLA_RAW_FILE",
        "OPENCELLID_RAW_FILE",
        "OSM_TOWERS_RAW_FILE",
        "TOWERS_FILE",
        "CELLS_FILE",
        "HANOI_BOUNDARY_FILE",
        "CONTEXT_GRID_FILE",
    ]:
        monkeypatch.setattr(config, name, tmp_path / name)
    rows.to_csv(config.TILES_FILE, index=False)
    factories = {
        "knn": lambda: KNNBaseline(2),
        "random_forest": lambda: RandomForestBaseline(n_estimators=2),
        "xgboost_only": lambda: XGBoostOnly(n_estimators=2, n_jobs=1),
    }
    monkeypatch.setattr(training, "REGIONAL_MODELS", factories)
    model_dir, report_dir = training.train_regional()
    bundle, meta = load_model("regional", model_dir.name)
    assert bundle["kind"] == "regional_model"
    assert bundle["model_name"] in factories
    assert meta["feature_columns"] == bundle["model"].columns
    assert len(pd.read_csv(report_dir / "out_of_fold.csv")) == len(rows)
    assert (report_dir / "final_fit_summary.json").is_file()
    fit_summary = json.loads((report_dir / "final_fit_summary.json").read_text())
    assert {row["model"] for row in fit_summary} == set(factories)
    assert np.isfinite(bundle["model"].predict(rows)).all()


def test_standalone_cv_evaluator_returns_expected_schema():
    from speedmap.cli.train_xgboost_only import evaluate_xgboost_only

    rows = tile_rows().reset_index(drop=True)
    expected_columns = [
        "fold",
        "model",
        "train_rows",
        "test_rows_scored",
        "mae",
        "rmse",
        "r2",
        "median_ae",
        "bias",
    ]
    frame = evaluate_xgboost_only(
        rows, n_folds=3, n_estimators=2, max_depth=2, n_jobs=1
    )
    assert list(frame.columns) == expected_columns
    assert len(frame) == 3
    assert (frame["model"] == "xgboost_only").all()
    assert np.isfinite(frame[["mae", "rmse"]]).all().all()
    assert (frame[["mae", "rmse"]] >= 0).all().all()
