"""Stage 5 - evaluate: decide whether the candidate may replace the production model.

Promotion gate (all must hold):
1. retraining is needed (monitor stage: no production model, unseen quarter, drift or degradation);
2. the candidate's cross-validated MAE beats the KNN and median baselines;
3. on held-out tiles of the new quarter, the candidate (trained with the new data) is no
   worse than max_mae_ratio x the same model trained without it (same folds, same rows).
The production model's live error is reported by the monitor stage; it is not used as the
comparison because production has already seen these tiles in earlier quarters.

Writes artifacts/mlops/metrics/evaluation_metrics.json.
Run: python -m speedmap.mlops.evaluate
"""

import numpy as np
import pandas as pd

from speedmap import config
from speedmap.mlops.common import (
    DATA_OUT,
    METRICS,
    get_logger,
    load_params,
    now_utc,
    read_json,
    write_json,
)


def main() -> None:
    log = get_logger("evaluate")
    params = load_params()
    history = read_json(METRICS / "training_history.json")
    monitoring = read_json(METRICS / "monitoring_metrics.json")
    oof = pd.read_csv(DATA_OUT / "oof_predictions.csv")

    new_quarter = monitoring["new_quarter"]
    new_rows = oof[(oof["quarter"].astype(str) == new_quarter) & (oof["tests"] >= config.MIN_TESTS_FOR_EVAL)]
    candidate_new_mae = float(np.mean(np.abs(new_rows["actual"] - new_rows["predicted"])))
    without_new_mae = float(np.mean(np.abs(new_rows["actual"] - new_rows["predicted_without_new"])))

    cv_mae = history["cv"]["mae"]
    beats_baselines = cv_mae < history["baselines"]["knn"]["mae"] and cv_mae < history["baselines"]["median"]["mae"]

    perf = monitoring["performance"]
    limit = without_new_mae * params["promotion"]["max_mae_ratio"]
    no_worse = candidate_new_mae <= limit
    comparison = (f"held-out {new_quarter} tiles ({len(new_rows)} rows): with new data {candidate_new_mae:.2f} "
                  f"vs without {without_new_mae:.2f} Mbps MAE (limit {limit:.2f})")

    gates = {
        "retrain_needed": monitoring["retrain_needed"],
        "beats_baselines": bool(beats_baselines),
        "new_data_does_not_hurt": bool(no_worse),
    }
    evaluation = {
        "created_at": now_utc(),
        "model": history["model"],
        "cv": history["cv"],
        "baselines": history["baselines"],
        "new_quarter": new_quarter,
        "candidate_new_quarter_mae": round(candidate_new_mae, 3),
        "without_new_data_mae": round(without_new_mae, 3),
        "production_live_mae": perf["live_mae"] if perf else None,
        "comparison": comparison,
        "gates": gates,
        "promote": all(gates.values()),
        "reasons_for_retraining": monitoring["reasons"],
    }
    write_json(METRICS / "evaluation_metrics.json", evaluation)
    log.info("Gates %s -> promote=%s (%s)", gates, evaluation["promote"], comparison)


if __name__ == "__main__":
    main()
