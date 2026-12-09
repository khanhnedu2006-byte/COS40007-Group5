"""Compatibility imports for the canonical speedmap model implementations."""

from speedmap.models.baselines import (
    KNNBaseline,
    RandomForestBaseline as _RandomForestBaseline,
)
from speedmap.models.conformal import ConformalInterval as ConformalInterval
from speedmap.models.xgboost_model import XGBoostOnly


class RandomForestBaseline(_RandomForestBaseline):
    """Legacy import path for the canonical Random Forest."""


MODEL_REGISTRY = {
    "knn": KNNBaseline,
    "random_forest": RandomForestBaseline,
    "xgboost_only": XGBoostOnly,
}
