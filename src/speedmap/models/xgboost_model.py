"""XGBoost speed prediction model."""

import numpy as np
from xgboost import XGBRegressor

from speedmap import config
from speedmap.models.base import BaseSpeedModel

DEFAULT_XGB_PARAMS = {
    "n_estimators": 250,
    "learning_rate": 0.03,
    "max_depth": 3,
    "min_child_weight": 10,
    "reg_alpha": 1.0,
    "reg_lambda": 10.0,
    "subsample": 0.7,
    "colsample_bytree": 0.5,
    "random_state": config.RANDOM_SEED,
}


class XGBoostOnly(BaseSpeedModel):
    name = "xgboost_only"

    def __init__(self, **xgb_params):
        self.params = {**DEFAULT_XGB_PARAMS, **xgb_params}
        self.columns = list(config.FEATURE_COLUMNS)
        self.model = XGBRegressor(**self.params)

    def _features(self, X):
        features = X[self.columns]
        if np.isinf(features.to_numpy(dtype=float)).any():
            raise ValueError("Features must not contain infinity")
        return features

    def fit(self, X, y, sample_weight=None):
        features = self._features(X)
        y = np.asarray(y, dtype=float)
        if y.ndim != 1 or len(y) != len(X) or not np.isfinite(y).all() or (y < 0).any():
            raise ValueError("Targets must be aligned, finite and non-negative")
        self.model.fit(features, y, sample_weight=sample_weight)
        return self

    def predict(self, X):
        return np.maximum(0.0, self.model.predict(self._features(X)))

    def get_params(self):
        return {**self.params, "target_space": "linear_mbps"}
