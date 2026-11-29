"""Register the candidate as the production model when the evaluate stage allows it.

Runs after `dvc repro` (outside the DVC graph, because the monitor stage reads the
registry). The workflow then runs `dvc add artifacts/mlops/registry` and `dvc push`.
Prints `promoted=true|false` for GitHub Actions ($GITHUB_OUTPUT).

Run: python -m speedmap.mlops.promote
"""

import os
import shutil

from speedmap.mlops.common import (
    CANDIDATE_MODEL,
    METADATA,
    METRICS,
    PRODUCTION_CARD,
    PRODUCTION_MODEL,
    REGISTRY,
    TRAIN_FILE,
    file_sha256,
    get_logger,
    now_utc,
    read_json,
    write_json,
)


def main() -> None:
    log = get_logger("training")
    evaluation = read_json(METRICS / "evaluation_metrics.json")
    train_sha = file_sha256(TRAIN_FILE)
    current = read_json(PRODUCTION_CARD) if PRODUCTION_CARD.exists() else {}
    # lần chạy lại (theo lịch) trên đúng dữ liệu cũ thì không promote lại
    already_live = current.get("training_data_sha256") == train_sha
    promoted = bool(evaluation["promote"]) and not already_live
    if already_live:
        log.info("Production model was already trained on this exact data; nothing to promote")
    if promoted:
        data_version = read_json(METADATA / "data_version.json")
        previous = current.get("model_version")
        version = now_utc().replace(":", "").replace("-", "").replace("+0000", "Z")
        REGISTRY.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CANDIDATE_MODEL, PRODUCTION_MODEL)
        write_json(PRODUCTION_CARD, {
            "model_version": version,
            "previous_version": previous,
            "model_name": evaluation["model"],
            "promoted_at": now_utc(),
            "git_commit": os.environ.get("GITHUB_SHA", "local"),
            "trained_quarters": data_version["quarters"],
            "training_rows": data_version["rows"]["train"],
            "training_data_sha256": train_sha,
            "cv_mae": evaluation["cv"]["mae"],
            "cv": evaluation["cv"],
            "new_quarter_mae": evaluation["candidate_new_quarter_mae"],
            "reasons": evaluation["reasons_for_retraining"],
        })
        (REGISTRY / "model_version.txt").write_text(version + "\n", encoding="utf-8")
        (REGISTRY / "last_retrain.txt").write_text(now_utc() + "\n", encoding="utf-8")
        log.info("Promoted %s as production model %s (previous %s)", evaluation["model"], version, previous)
    elif not already_live:
        log.info("Candidate not promoted: gates %s", evaluation["gates"])
    print(f"promoted={'true' if promoted else 'false'}")


if __name__ == "__main__":
    main()
