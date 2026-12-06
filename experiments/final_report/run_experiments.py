"""Extra experiments for the Final Applied Project Report (same 5 spatial folds as the main comparison).

Run from this folder: SPEEDMAP_ROOT=../.. python run_experiments.py
Outputs go to results/.
"""
from functools import partial

import numpy as np
import pandas as pd
from sklearn.model_selection import KFold

from speedmap import config
from speedmap.evaluation import cv
from speedmap.evaluation.cv import evaluate_baselines
from speedmap.models.baselines import KNNBaseline, RandomForestBaseline
from speedmap.models.hybrid import XGBoostOnly

COLS = ["tile_mae", "tile_rmse", "tile_r2", "area_mae_mbps", "area_rmse_mbps", "area_r2_mbps", "area_bias_mbps"]
tiles = pd.read_csv(config.TILES_FILE, dtype={"quadkey": str})


def score(factories):
    return evaluate_baselines(tiles, model_factories=factories)[2]


class Median:
    """Luôn dự đoán median của tập train trong fold."""
    def fit(self, X, y, sample_weight=None):
        self.m = float(np.median(y))
        return self

    def predict(self, X):
        return np.full(len(X), self.m)


# 1) baseline median trên cùng fold
s = score({"median": Median})
s[["model"] + COLS].to_csv("results/median_baseline.csv", index=False)
print(s[["model"] + COLS].round(3).to_string(index=False))

# 2) grid nhỏ cho Random Forest và XGBoost
rows = []
for n in (100, 300, 600):
    for leaf in (1, 5, 10):
        r = score({"random_forest": partial(RandomForestBaseline, n_estimators=n, min_samples_leaf=leaf)}).iloc[0]
        rows.append({"config": f"rf_n{n}_leaf{leaf}", **r[COLS].to_dict()})
for depth in (3, 6, 9):
    for lr in (0.03, 0.1):
        r = score({"xgboost_only": partial(XGBoostOnly, max_depth=depth, learning_rate=lr)}).iloc[0]
        rows.append({"config": f"xgb_d{depth}_lr{lr}", **r[COLS].to_dict()})
pd.DataFrame(rows).to_csv("results/tuning_results.csv", index=False)
print(pd.DataFrame(rows).round(3).to_string(index=False))

# 3) bỏ ô có ít hơn k thiết bị khỏi tập train
rows = []
for k in (1, 3, 5, 10):
    class RFk(RandomForestBaseline):
        def fit(self, X, y, sample_weight=None, _k=k):
            keep = (X["devices"] >= _k).to_numpy()
            return super().fit(X[keep], y[keep], None if sample_weight is None else sample_weight[keep])
    r = score({"random_forest": RFk}).iloc[0]
    rows.append({"k": k, "tiles_removed": int((tiles.devices < k).sum()), **r[COLS].to_dict()})
pd.DataFrame(rows).to_csv("results/min_devices.csv", index=False)
print(pd.DataFrame(rows).round(3).to_string(index=False))

# 4) chia ngẫu nhiên so với chia theo khối 2 km
fac = {"knn": KNNBaseline, "random_forest": RandomForestBaseline}
a = score(fac).assign(split="spatial 2 km blocks")
cv.spatial_folds = lambda df, n_folds=5: KFold(n_splits=n_folds, shuffle=True, random_state=42).split(df)
b = score(fac).assign(split="random tiles")
out = pd.concat([a, b])[["split", "model"] + COLS]
out.to_csv("results/split_check.csv", index=False)
print(out.round(3).to_string(index=False))
