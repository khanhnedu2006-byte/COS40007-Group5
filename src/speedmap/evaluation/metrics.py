"""Evaluation metrics.   Owner: Person 2"""

import json
import math
from pathlib import Path

import numpy as np
from sklearn.metrics import (
    mean_absolute_error,
    median_absolute_error,
    r2_score,
    root_mean_squared_error,
)

from speedmap import config

METRIC_NAMES = ("mae", "rmse", "r2", "median_ae", "bias")


def mae(y_true, y_pred) -> float:
    return float(mean_absolute_error(y_true, y_pred))


def rmse(y_true, y_pred) -> float:
    return float(root_mean_squared_error(y_true, y_pred))


def r2(y_true, y_pred) -> float:
    """Share of variance explained; NaN when fewer than two points or a constant target."""
    true = np.asarray(y_true, dtype=float)
    if len(true) < 2 or np.ptp(true) == 0:
        return float("nan")
    return float(r2_score(true, y_pred))


def median_ae(y_true, y_pred) -> float:
    return float(median_absolute_error(y_true, y_pred))


def bias(y_true, y_pred) -> float:
    """Mean signed error in Mbps; positive means the model over-predicts."""
    return float(np.mean(np.asarray(y_pred, dtype=float) - np.asarray(y_true, dtype=float)))


def coverage(y_true, low, high) -> float:
    """Share of true values inside [low, high]. Target: 0.75 to 0.85 for an 80% range."""
    true, low, high = (np.asarray(x, dtype=float) for x in (y_true, low, high))
    if (
        true.ndim != 1
        or not len(true)
        or true.shape != low.shape
        or true.shape != high.shape
    ):
        raise ValueError("Coverage inputs must be non-empty aligned vectors")
    if not all(np.isfinite(x).all() for x in (true, low, high)) or (low > high).any():
        raise ValueError("Coverage inputs must be finite with ordered bounds")
    return float(np.mean((true >= low) & (true <= high)))


def all_metrics(y_true, y_pred) -> dict:
    return {
        "mae": mae(y_true, y_pred),
        "rmse": rmse(y_true, y_pred),
        "r2": r2(y_true, y_pred),
        "median_ae": median_ae(y_true, y_pred),
        "bias": bias(y_true, y_pred),
    }


def final_fit_row(name: str, model, data) -> dict:
    """In-sample metrics of the all-data model on rows with enough tests.

    These are optimistic by construction; read them next to the out-of-fold
    cross-validation metrics to see how much the model overfits.
    """
    scored = data[data["tests"] >= config.MIN_TESTS_FOR_EVAL]
    predicted = np.asarray(model.predict(scored), dtype=float)
    return {
        "model": name,
        "evaluation": "in_sample",
        "rows_scored": len(scored),
        **all_metrics(scored[config.TARGET_COLUMN].to_numpy(dtype=float), predicted),
    }


def _json_safe(value):
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (np.floating, float)):
        num = float(value)
        return None if not math.isfinite(num) else num
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def write_json_report(path: Path, payload) -> Path:
    """Write a JSON report with finite numbers (NaN/Inf mapped to null)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(_json_safe(payload), indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return path
