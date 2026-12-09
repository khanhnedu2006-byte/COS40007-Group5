"""Stage 3 - monitor: data drift and live performance of the current production model.

Drift: Population Stability Index (PSI, 10 reference-quantile bins) and the two-sample
Kolmogorov-Smirnov test for every model feature and the target, new batch vs reference.
Performance: the production model predicts the new batch before any retraining; its
error is compared with the cross-validated error recorded when it was promoted.

Writes monitoring/reports/drift_report.json and artifacts/mlops/metrics/monitoring_metrics.json.
Run: python -m speedmap.mlops.monitor
"""

import sys

import joblib
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

from speedmap import config
from speedmap.mlops.common import (
    METRICS,
    NEW_FILE,
    PRODUCTION_CARD,
    PRODUCTION_MODEL,
    REFERENCE_FILE,
    REPORTS,
    append_alert,
    get_logger,
    load_params,
    model_columns,
    now_utc,
    read_json,
    write_json,
)


def psi(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index with bins at reference quantiles (missing values ignored)."""
    reference = reference[np.isfinite(reference)]
    current = current[np.isfinite(current)]
    if len(reference) == 0 or len(current) == 0:
        return float("nan")
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    if len(edges) < 2:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    ref_share = np.histogram(reference, edges)[0] / len(reference)
    cur_share = np.histogram(current, edges)[0] / len(current)
    # tránh log(0) cho bin rỗng
    ref_share = np.clip(ref_share, 1e-4, None)
    cur_share = np.clip(cur_share, 1e-4, None)
    return float(np.sum((cur_share - ref_share) * np.log(cur_share / ref_share)))


def drift_table(reference: pd.DataFrame, new: pd.DataFrame, columns: list[str], params: dict) -> pd.DataFrame:
    rows = []
    for col in columns:
        ref = reference[col].to_numpy(dtype=float)
        cur = new[col].to_numpy(dtype=float)
        value = psi(ref, cur, params["bins"])
        ref_f, cur_f = ref[np.isfinite(ref)], cur[np.isfinite(cur)]
        p_value = float(ks_2samp(ref_f, cur_f).pvalue) if len(ref_f) and len(cur_f) else float("nan")
        rows.append({
            "feature": col,
            "psi": round(value, 4),
            "ks_pvalue": p_value,
            "reference_mean": round(float(np.nanmean(ref)), 3),
            "new_mean": round(float(np.nanmean(cur)), 3),
            "drifted": bool(value >= params["psi_threshold"]),
        })
    return pd.DataFrame(rows)


def _load_production_model(path):
    """Load the production model, supporting pickles saved before xgboost_model rename."""
    try:
        return joblib.load(path)
    except ModuleNotFoundError as exc:
        if exc.name != "speedmap.models.hybrid":
            raise
        from speedmap.models import xgboost_model

        previous = sys.modules.get("speedmap.models.hybrid")
        sys.modules["speedmap.models.hybrid"] = xgboost_model
        try:
            return joblib.load(path)
        finally:
            if previous is None:
                sys.modules.pop("speedmap.models.hybrid", None)
            else:
                sys.modules["speedmap.models.hybrid"] = previous


def live_performance(new: pd.DataFrame) -> dict | None:
    if not PRODUCTION_MODEL.exists() or not PRODUCTION_CARD.exists():
        return None
    card = read_json(PRODUCTION_CARD)
    model = _load_production_model(PRODUCTION_MODEL)
    scored = new[new["tests"] >= config.MIN_TESTS_FOR_EVAL]
    actual = scored[config.TARGET_COLUMN].to_numpy(dtype=float)
    predicted = model.predict(scored)
    mae = float(np.mean(np.abs(actual - predicted)))
    return {
        "model_version": card["model_version"],
        "trained_quarters": card["trained_quarters"],
        "rows_scored": len(scored),
        "live_mae": round(mae, 3),
        "reference_cv_mae": card["cv_mae"],
        "mae_ratio": round(mae / card["cv_mae"], 4),
        # True khi model production đã được train trên chính quý này (sai số không còn là "live")
        "in_sample": str(new["quarter"].iloc[0]) in card["trained_quarters"],
    }


def main() -> None:
    log = get_logger("monitoring")
    params = load_params()
    reference = pd.read_csv(REFERENCE_FILE)
    new = pd.read_csv(NEW_FILE)
    new_quarter = str(new["quarter"].iloc[0])

    columns = model_columns(new.columns) + [config.TARGET_COLUMN]
    table = drift_table(reference, new, columns, params["drift"])
    features = table[table.feature != config.TARGET_COLUMN]
    drifted_share = float(features["drifted"].mean())
    target_row = table[table.feature == config.TARGET_COLUMN].iloc[0]
    dataset_drift = drifted_share >= params["drift"]["max_drifted_share"]

    perf = live_performance(new)
    degraded = bool(perf and perf["mae_ratio"] > 1 + params["monitoring"]["max_mae_increase"])
    unseen_quarter = perf is None or new_quarter not in perf["trained_quarters"]

    reasons = []
    if perf is None:
        reasons.append("no production model yet")
    if unseen_quarter and perf is not None:
        reasons.append(f"new quarter {new_quarter} not used by production model")
    if dataset_drift:
        reasons.append(f"feature drift in {drifted_share:.0%} of features")
    if target_row["drifted"]:
        reasons.append(f"target drift (PSI {target_row['psi']:.3f})")
    if degraded:
        reasons.append(f"live MAE {perf['live_mae']:.1f} is {perf['mae_ratio']:.2f}x the CV MAE")

    drift_report = {
        "created_at": now_utc(),
        "new_quarter": new_quarter,
        "reference_rows": len(reference),
        "new_rows": len(new),
        "psi_threshold": params["drift"]["psi_threshold"],
        "drifted_feature_share": round(drifted_share, 4),
        "dataset_drift": dataset_drift,
        "target_psi": float(target_row["psi"]),
        "target_drift": bool(target_row["drifted"]),
        "features": table.to_dict(orient="records"),
    }
    write_json(REPORTS / "drift_report.json", drift_report)
    monitoring = {
        "created_at": now_utc(),
        "new_quarter": new_quarter,
        "drifted_feature_share": round(drifted_share, 4),
        "dataset_drift": dataset_drift,
        "target_psi": float(target_row["psi"]),
        "performance": perf,
        "performance_degraded": degraded,
        "retrain_needed": bool(reasons),
        "reasons": reasons,
    }
    write_json(METRICS / "monitoring_metrics.json", monitoring)

    if dataset_drift or target_row["drifted"]:
        append_alert("drift", f"Drift detected in quarter {new_quarter}",
                     {"drifted_feature_share": drifted_share, "target_psi": float(target_row["psi"])})
    if degraded:
        append_alert("performance", f"Production model error increased on {new_quarter}", perf)
    log.info("Quarter %s: drifted features %.0f%%, target PSI %.3f, live perf %s, retrain needed: %s (%s)",
             new_quarter, drifted_share * 100, target_row["psi"], perf, bool(reasons), "; ".join(reasons) or "-")


if __name__ == "__main__":
    main()
