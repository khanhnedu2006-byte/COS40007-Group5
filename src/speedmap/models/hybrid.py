"""Physics-guided XGBoost model and ablation models."""

from typing import ClassVar

import numpy as np
from sklearn.linear_model import Ridge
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


class HybridModel(BaseSpeedModel):
    name = "hybrid"

    def __init__(self, **xgb_params):
        self.params = {**DEFAULT_XGB_PARAMS, **xgb_params}
        self.columns = list(config.FEATURE_COLUMNS)
        self.physics_calibrator = Ridge(alpha=1.0)
        self.model = XGBRegressor(**self.params)

    def _features(self, X):
        features = X[self.columns]
        theory = features["theory_mbps"].to_numpy(dtype=float)
        if not np.isfinite(theory).all() or (theory < 0).any():
            raise ValueError(
                "Hybrid model requires finite non-negative theory_mbps; rebuild features with physics"
            )
        if np.isinf(features.to_numpy(dtype=float)).any():
            raise ValueError("Features must not contain infinity")
        return features

    @staticmethod
    def _physics_input(features) -> np.ndarray:
        return np.log1p(features["theory_mbps"].to_numpy(dtype=float)).reshape(-1, 1)

    def fit(self, X, y, sample_weight=None):
        features = self._features(X)
        y = np.asarray(y, dtype=float)
        if y.ndim != 1 or len(y) != len(X) or not np.isfinite(y).all() or (y < 0).any():
            raise ValueError("Targets must be aligned, finite and non-negative")
        physics_x = self._physics_input(features)
        self.physics_calibrator = Ridge(alpha=1.0).fit(
            physics_x, y, sample_weight=sample_weight
        )
        prior = self.physics_calibrator.predict(physics_x)
        residual = y - prior
        self.model.fit(features, residual, sample_weight=sample_weight)
        return self

    def correction(self, X) -> np.ndarray:
        return self.model.predict(self._features(X))

    def predict(self, X):
        features = self._features(X)
        prior = self.physics_calibrator.predict(self._physics_input(features))
        return np.maximum(0.0, prior + self.model.predict(features))

    def get_params(self):
        return {
            **self.params,
            "target_space": "linear_mbps",
            "physics_calibration": "ridge_log1p",
        }


class PhysicsOnly(BaseSpeedModel):
    name = "physics_only"
    columns: ClassVar[list[str]] = ["theory_mbps"]

    def fit(self, X, y, sample_weight=None):
        self.predict(X)
        return self

    def predict(self, X):
        result = X["theory_mbps"].to_numpy(dtype=float)
        if not np.isfinite(result).all() or (result < 0).any():
            raise ValueError("Physics model requires finite non-negative theory_mbps")
        return result


class XGBoostOnly(BaseSpeedModel):
    name = "xgboost_only"

    def __init__(self, **xgb_params):
        self.params = {**DEFAULT_XGB_PARAMS, **xgb_params}
        self.columns = [c for c in config.FEATURE_COLUMNS if c != "theory_mbps"]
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
