"""Stage 2 - validate: data-quality gate for the newly pushed batch.

Writes monitoring/reports/data_quality.json and exits with status 1 when a check
fails, which stops `dvc repro` before any retraining.

Run: python -m speedmap.mlops.validate
"""

import sys

import numpy as np
import pandas as pd

from speedmap import config
from speedmap.data.boundary import contains
from speedmap.mlops.common import (
    NEW_FILE,
    REPORTS,
    append_alert,
    get_logger,
    load_params,
    now_utc,
    write_json,
)

ID_COLUMNS = ["quarter", "quadkey", "tests", config.GROUP_COLUMN, config.WEIGHT_COLUMN, config.TARGET_COLUMN]


def check_batch(new: pd.DataFrame, params: dict) -> list[dict]:
    q = params["quality"]
    required_features = [c for c in config.FEATURE_COLUMNS if c not in config.OPTIONAL_FEATURES]
    checks = []

    def add(name, passed, detail):
        checks.append({"check": name, "passed": bool(passed), "detail": detail})

    missing_cols = [c for c in ID_COLUMNS + list(config.FEATURE_COLUMNS) if c not in new.columns]
    add("schema", not missing_cols, {"missing_columns": missing_cols})
    if missing_cols:
        return checks

    add("min_rows", len(new) >= q["min_rows"], {"rows": len(new), "min_rows": q["min_rows"]})

    missing = new[required_features + ID_COLUMNS].isna().mean()
    worst = missing.sort_values(ascending=False).head(3).round(4).to_dict()
    add("missing_values", (missing <= q["max_missing_share"]).all(),
        {"max_missing_share": q["max_missing_share"], "worst_columns": worst})

    dupes = int(new.duplicated(["quadkey", "quarter"]).sum())
    add("duplicates", dupes == 0, {"duplicate_tile_quarters": dupes})

    target = new[config.TARGET_COLUMN]
    add("target_range", target.between(0, q["max_download_mbps"]).all(),
        {"min": float(target.min()), "max": float(target.max()), "allowed_max": q["max_download_mbps"]})

    add("tests_positive", (new["tests"] >= 1).all(), {"min_tests": int(new["tests"].min())})

    inside = contains(new["latitude"].to_numpy(), new["longitude"].to_numpy())
    add("inside_study_area", inside.all(), {"rows_outside": int((~inside).sum())})

    numeric = new[required_features].to_numpy(dtype=float)
    add("finite_features", np.isfinite(numeric[~np.isnan(numeric)]).all(), {})
    return checks


def main() -> None:
    log = get_logger("validate")
    params = load_params()
    new = pd.read_csv(NEW_FILE)
    checks = check_batch(new, params)
    passed = all(c["passed"] for c in checks)
    report = {
        "created_at": now_utc(),
        "quarter": str(new["quarter"].iloc[0]) if "quarter" in new and len(new) else None,
        "rows": len(new),
        "passed": passed,
        "checks": checks,
    }
    write_json(REPORTS / "data_quality.json", report)
    for c in checks:
        log.info("%s: %s %s", c["check"], "PASS" if c["passed"] else "FAIL", c["detail"])
    if not passed:
        failed = [c["check"] for c in checks if not c["passed"]]
        append_alert("data_quality", "New batch failed the data-quality gate", {"failed_checks": failed})
        log.error("Data-quality gate failed; retraining stopped")
        sys.exit(1)


if __name__ == "__main__":
    main()
