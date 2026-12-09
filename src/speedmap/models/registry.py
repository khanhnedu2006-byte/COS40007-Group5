"""All models by name, so evaluation code can loop over them."""

from speedmap.models.baselines import KNNBaseline, RandomForestBaseline
from speedmap.models.xgboost_model import XGBoostOnly

MODELS = {
    "knn": KNNBaseline,
    "random_forest": RandomForestBaseline,
    "xgboost_only": XGBoostOnly,
}

BASELINES = ["knn", "random_forest"]
