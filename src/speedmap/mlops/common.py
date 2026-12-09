"""Shared paths, parameters and helpers for the retraining and monitoring pipeline (Group Task 3)."""

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import yaml

from speedmap import config

ROOT = config.ROOT
PARAMS_FILE = ROOT / "params.yaml"

BATCHES_DIR = ROOT / "data" / "mlops" / "batches"

WORK = ROOT / "artifacts" / "mlops"
DATA_OUT = WORK / "data"
MODELS_OUT = WORK / "models"
METRICS = WORK / "metrics"
METADATA = WORK / "metadata"
REGISTRY = WORK / "registry"

MONITORING = ROOT / "monitoring"
REPORTS = MONITORING / "reports"
ALERTS = MONITORING / "alerts"
LOGS = MONITORING / "logs"

TRAIN_FILE = DATA_OUT / "train.csv"
REFERENCE_FILE = DATA_OUT / "reference.csv"
NEW_FILE = DATA_OUT / "new.csv"
CANDIDATE_MODEL = MODELS_OUT / "candidate.joblib"
PRODUCTION_MODEL = REGISTRY / "production.joblib"
PRODUCTION_CARD = REGISTRY / "production.json"


def load_params() -> dict:
    return yaml.safe_load(PARAMS_FILE.read_text(encoding="utf-8"))


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def append_alert(kind: str, message: str, details: dict | None = None) -> dict:
    """Append one alert to monitoring/alerts/alerts.jsonl (history kept in git)."""
    alert = {"time": now_utc(), "type": kind, "message": message, "details": details or {}}
    ALERTS.mkdir(parents=True, exist_ok=True)
    with (ALERTS / "alerts.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(alert, default=str) + "\n")
    return alert


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def get_logger(name: str) -> logging.Logger:
    LOGS.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(f"speedmap.mlops.{name}")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        for handler in (logging.FileHandler(LOGS / f"{name}.log", encoding="utf-8"), logging.StreamHandler()):
            handler.setFormatter(fmt)
            logger.addHandler(handler)
    return logger


def model_columns(columns) -> list[str]:
    """Features used by the pipeline model: all shared features except the unfinished physics column."""
    return [c for c in config.FEATURE_COLUMNS if c != "theory_mbps" and c in columns]
