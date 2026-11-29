"""Stage 1 - ingest: combine the versioned quarterly batches into train / reference / new tables.

Each file in data/mlops/batches is one Ookla quarter in the training-table schema
(data/processed/hanoi_train.csv). The newest quarter is treated as the newly pushed
data; all earlier quarters form the reference distribution used for drift checks.

Run: python -m speedmap.mlops.ingest
"""

import pandas as pd

from speedmap.mlops.common import (
    BATCHES_DIR,
    DATA_OUT,
    METADATA,
    NEW_FILE,
    REFERENCE_FILE,
    TRAIN_FILE,
    file_sha256,
    get_logger,
    now_utc,
    write_json,
)


def quarter_key(quarter: str) -> tuple[int, int]:
    year, q = str(quarter).split("-")
    return int(year), int(q)


def load_batches() -> pd.DataFrame:
    files = sorted(BATCHES_DIR.glob("*.csv"))
    if len(files) < 2:
        raise SystemExit(f"Need at least two batches in {BATCHES_DIR}, found {len(files)}")
    frames = []
    for path in files:
        frame = pd.read_csv(path)
        frame["batch_file"] = path.name
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def main() -> None:
    log = get_logger("ingest")
    data = load_batches()
    quarters = sorted(data["quarter"].astype(str).unique(), key=quarter_key)
    newest = quarters[-1]
    new = data[data["quarter"].astype(str) == newest]
    reference = data[data["quarter"].astype(str) != newest]

    DATA_OUT.mkdir(parents=True, exist_ok=True)
    data.drop(columns="batch_file").to_csv(TRAIN_FILE, index=False)
    reference.drop(columns="batch_file").to_csv(REFERENCE_FILE, index=False)
    new.drop(columns="batch_file").to_csv(NEW_FILE, index=False)

    version = {
        "created_at": now_utc(),
        "quarters": quarters,
        "new_quarter": newest,
        "rows": {"train": len(data), "reference": len(reference), "new": len(new)},
        "batch_sha256": {p.name: file_sha256(p) for p in sorted(BATCHES_DIR.glob("*.csv"))},
    }
    write_json(METADATA / "data_version.json", version)
    (METADATA / "data_version.txt").write_text(
        f"{quarters[0]}..{newest} ({len(quarters)} quarters, {len(data)} rows)\n", encoding="utf-8"
    )
    log.info("Ingested %d quarters (%d rows); new quarter %s has %d rows", len(quarters), len(data), newest, len(new))


if __name__ == "__main__":
    main()
