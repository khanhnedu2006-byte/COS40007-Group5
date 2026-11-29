"""Stage 4 - train: spatial cross-validation and a candidate model fitted on all batches.

Folds hold out whole 2 km spatial blocks (every quarter of a tile stays in the same
fold), so scores measure performance in places the model has not seen.

In every fold a second model is fitted without the newest quarter. Both models then
predict the same held-out tiles of the newest quarter, which gives the evaluate stage a
like-for-like answer to "does retraining with the new data help?".

Writes artifacts/mlops/models/candidate.joblib, artifacts/mlops/metrics/training_history.json
and the out-of-fold predictions used by the evaluate stage.
Run: python -m speedmap.mlops.train
"""

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from speedmap import config
from speedmap.mlops.common import (
    CANDIDATE_MODEL,
    DATA_OUT,
    METRICS,
    TRAIN_FILE,
    get_logger,
    load_params,
    now_utc,
    write_json,
)
from speedmap.models.baselines import KNNBaseline
from speedmap.models.hybrid import XGBoostOnly

MODELS = {"xgboost_only": XGBoostOnly}


def build_model(params: dict):
    name = params["model"]["name"]
    if name not in MODELS:
        raise SystemExit(f"Unknown model {name}; choose one of {sorted(MODELS)}")
    return MODELS[name](**params["model"].get("hyperparameters", {}))


def scores(actual: np.ndarray, predicted: np.ndarray) -> dict:
    levels_a = [config.quality_level(v) for v in actual]
    levels_p = [config.quality_level(v) for v in predicted]
    return {
        "mae": round(float(np.mean(np.abs(actual - predicted))), 3),
        "rmse": round(float(np.sqrt(np.mean((actual - predicted) ** 2))), 3),
        "level_accuracy": round(float(np.mean([a == p for a, p in zip(levels_a, levels_p)])), 4),
    }


def main() -> None:
    log = get_logger("training")
    params = load_params()
    data = pd.read_csv(TRAIN_FILE)
    y = data[config.TARGET_COLUMN].to_numpy(dtype=float)
    w = data[config.WEIGHT_COLUMN].to_numpy(dtype=float)
    scored_mask = data["tests"].to_numpy() >= config.MIN_TESTS_FOR_EVAL

    oof = np.full(len(data), np.nan)
    oof_knn = np.full(len(data), np.nan)
    oof_median = np.full(len(data), np.nan)
    oof_without_new = np.full(len(data), np.nan)
    newest = max(data["quarter"].astype(str).unique(), key=lambda q: tuple(map(int, q.split("-"))))
    is_new = (data["quarter"].astype(str) == newest).to_numpy()
    folds = []
    splitter = GroupKFold(n_splits=params["model"]["folds"])
    for fold, (tr, te) in enumerate(splitter.split(data, groups=data[config.GROUP_COLUMN]), start=1):
        model = build_model(params).fit(data.iloc[tr], y[tr], w[tr])
        oof[te] = model.predict(data.iloc[te])
        oof_knn[te] = KNNBaseline().fit(data.iloc[tr], y[tr], w[tr]).predict(data.iloc[te])
        oof_median[te] = np.median(y[tr])
        tr_old = tr[~is_new[tr]]
        te_new = te[is_new[te]]
        old_model = build_model(params).fit(data.iloc[tr_old], y[tr_old], w[tr_old])
        oof_without_new[te_new] = old_model.predict(data.iloc[te_new])
        te_scored = te[scored_mask[te]]
        folds.append({"fold": fold, "train_rows": len(tr), "test_rows_scored": len(te_scored),
                      **scores(y[te_scored], oof[te_scored])})
        log.info("fold %d: %s", fold, folds[-1])

    s = scored_mask
    history = {
        "created_at": now_utc(),
        "model": params["model"]["name"],
        "rows": len(data),
        "rows_scored": int(s.sum()),
        "new_quarter": newest,
        "quarters": sorted(data["quarter"].astype(str).unique()),
        "folds": folds,
        "cv": scores(y[s], oof[s]),
        "baselines": {"knn": scores(y[s], oof_knn[s]), "median": scores(y[s], oof_median[s])},
    }
    write_json(METRICS / "training_history.json", history)
    pd.DataFrame({
        "quarter": data["quarter"], "quadkey": data["quadkey"], "tests": data["tests"],
        "actual": y, "predicted": oof, "predicted_without_new": oof_without_new,
        "knn": oof_knn, "median": oof_median,
    }).to_csv(DATA_OUT / "oof_predictions.csv", index=False)

    final = build_model(params).fit(data, y, w)
    CANDIDATE_MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(final, CANDIDATE_MODEL)
    log.info("CV %s | KNN %s | median %s", history["cv"], history["baselines"]["knn"], history["baselines"]["median"])


if __name__ == "__main__":
    main()
