"""Evaluate and save the non-physics XGBoost-only model.

Run from the repository root with the project virtual environment::

    .venv/bin/python -m speedmap.cli.train_xgboost_only

The script uses the same five spatial folds and evaluation-row filter as the
baseline models. It writes ``artifacts/reports/cv_xgboost_only.csv`` and saves
a model fitted on all rows under ``artifacts/models/xgboost_only``.
"""

import hashlib

import pandas as pd
from sklearn.model_selection import GroupKFold

from speedmap import config
from speedmap.artifacts import save_model
from speedmap.evaluation.metrics import (
    METRIC_NAMES,
    all_metrics,
    final_fit_row,
    write_json_report,
)
from speedmap.models.hybrid import XGBoostOnly


def evaluate_xgboost_only(
    data: pd.DataFrame,
    n_folds: int = config.CV_FOLDS,
    **xgb_params,
) -> pd.DataFrame:
    """Evaluate XGBoost-only while holding out complete spatial blocks."""
    results: list[dict[str, int | float | str]] = []
    splitter = GroupKFold(n_splits=n_folds)
    for fold, (train_idx, test_idx) in enumerate(
        splitter.split(data, groups=data[config.GROUP_COLUMN]), start=1
    ):
        train = data.iloc[train_idx]
        test = data.iloc[test_idx]
        test = test[test["tests"] >= config.MIN_TESTS_FOR_EVAL]
        if test.empty:
            raise ValueError(f"Fold {fold} has no test rows with enough speed tests")

        model = XGBoostOnly(**xgb_params).fit(
            train,
            train[config.TARGET_COLUMN].to_numpy(),
            train[config.WEIGHT_COLUMN].to_numpy(),
        )
        actual = test[config.TARGET_COLUMN].to_numpy()
        predicted = model.predict(test)
        results.append(
            {
                "fold": fold,
                "model": "xgboost_only",
                "train_rows": len(train),
                "test_rows_scored": len(test),
                **all_metrics(actual, predicted),
            }
        )
    return pd.DataFrame(results)


def main() -> None:
    """Evaluate XGBoost-only, then save the report and final fitted model."""
    data = pd.read_csv(config.TRAIN_FILE, dtype={"quadkey": str})
    from speedmap.data.boundary import require_study_area

    require_study_area(data)
    results = evaluate_xgboost_only(data)

    config.ARTIFACTS_REPORTS.mkdir(parents=True, exist_ok=True)
    report_path = config.ARTIFACTS_REPORTS / "cv_xgboost_only.csv"
    results.to_csv(report_path, index=False)
    metrics = {
        name: float(results[name].mean()) for name in METRIC_NAMES
    }

    final_model = XGBoostOnly().fit(
        data,
        data[config.TARGET_COLUMN].to_numpy(),
        data[config.WEIGHT_COLUMN].to_numpy(),
    )
    fit_row = final_fit_row("xgboost_only", final_model, data)
    fit_path = config.ARTIFACTS_REPORTS / "final_fit_xgboost_only.json"
    write_json_report(fit_path, fit_row)
    metrics.update({f"fit_{k}": v for k, v in fit_row.items() if k in METRIC_NAMES})
    input_digest = hashlib.sha256(config.TRAIN_FILE.read_bytes()).hexdigest()
    run_dir = save_model(
        final_model,
        "xgboost_only",
        metrics=metrics,
        params=final_model.get_params(),
        feature_columns=final_model.columns,
        notes=(
            f"Spatial {config.CV_FOLDS}-fold CV; test rows require >= "
            f"{config.MIN_TESTS_FOR_EVAL} tests; fitted with {config.WEIGHT_COLUMN}; "
            f"theory_mbps excluded; training file SHA-256: {input_digest}"
        ),
    )

    print(results.to_string(index=False))
    print(f"\nMean fold metrics: {metrics}")
    print(f"Report: {report_path}")
    print(f"Final-fit (in-sample) report: {fit_path}")
    print(f"Model: {run_dir}")


if __name__ == "__main__":
    main()
