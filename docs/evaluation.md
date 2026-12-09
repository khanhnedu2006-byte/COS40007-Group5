# How Evaluation Works

This repository evaluates mobile download-speed models across four distinct workflows, all built around **spatial block splitting** so models are tested on geographic areas they did not train on.

## Overview

| Workflow | Entrypoints | Input data | Split strategy | Scoring unit | Key outputs |
| --- | --- | --- | --- | --- | --- |
| **Regional pooled-tile evaluation** *(primary app workflow)* | `speedmap.cli.train_baselines`, `speedmap.cli.run_pipeline --step baselines\|hybrid` | `data/processed/hanoi_tiles.csv` (1 row per quadkey pooled over latest 4 quarters) | 5-fold `GroupKFold` on 2 km `block_id` | Tile (`tests >= 3`) + 500 m circle (`total tests >= 30`) | `artifacts/reports/regional/<run>/` (`summary.csv`, `fold_metrics.csv`, `out_of_fold.csv`, `final_fit_summary.json`, `manifest.json`) |
| **Standalone tile-quarter CV** | `speedmap.cli.train_{knn,random_forest,xgboost_only,hybrid,physics_only}` | `data/processed/hanoi_train.csv` (tile-quarter rows) | 5-fold `GroupKFold` on 2 km `block_id` | Tile-quarter (`tests >= 3`) | `artifacts/reports/cv_<model>.csv`, `artifacts/reports/final_fit_<model>.json` |
| **MLOps monitoring & promotion gate** *(Group Task 3)* | `speedmap.mlops.{monitor,train,evaluate,promote}` via `dvc.yaml` | Quarterly batches in `data/mlops/batches/` | 5-fold `GroupKFold` on `block_id` + with/without new-quarter ablation | Tile-quarter (`tests >= 3`) | `artifacts/mlops/metrics/` (`monitoring_metrics.json`, `training_history.json`, `evaluation_metrics.json`), `monitoring/reports/` |
| **TensorFlow holdout** *(Group Task 2)* | `speedmap.cli.group_task_model` | `data/processed/hanoi_train.csv` or `data/ci/hanoi_train.csv` | Single 80/20 random holdout of 2 km `block_id`s (seed `42`) | Tile-quarter (`tests >= 3`) | `metrics.txt`, `model_results.png` |

## Spatial splitting and study area

- **Study area check:** `require_study_area()` in `src/speedmap/data/boundary.py` validates that every evaluated observation lies inside the union of Hanoi's 12 historical urban districts (`data/reference/hanoi_inner_boundary.geojson`).
- **2 km spatial blocks:** `spatial_block_id()` in `src/speedmap/features/spatial.py` assigns each `(latitude, longitude)` point to a `2.0 km × 2.0 km` grid cell (`config.SPATIAL_BLOCK_KM = 2.0`) anchored at `config.HANOI_CENTER` and stores the integer ID in `block_id` (`config.GROUP_COLUMN`).
- **Group cross-validation:** `spatial_folds()` in `src/speedmap/evaluation/cv.py` uses `sklearn.model_selection.GroupKFold(n_splits=config.CV_FOLDS)` (`5`) grouped by `block_id`. Every tile—and all quarters belonging to the same tile in tile-quarter tables—stays in one fold and is held out exactly once.

## Core metrics

Implemented in `src/speedmap/evaluation/metrics.py` (`METRIC_NAMES = ("mae", "rmse", "r2", "median_ae", "bias")`), all scored on `download_mbps` in Mbps:

- `mae`: `mean_absolute_error`
- `rmse`: `root_mean_squared_error`
- `r2`: `r2_score` (returns `NaN` when fewer than 2 points exist or the target is constant)
- `median_ae`: `median_absolute_error`
- `bias`: `mean(y_pred - y_true)` (positive indicates over-prediction; negative indicates under-prediction)
- `coverage(y_true, low, high)`: share of true targets inside `[low, high]` for split-conformal intervals (target `0.75` to `0.85` for `config.CONFIDENCE_LEVEL = 0.80`)

Tile-level scoring filters out sparse observations using `tests >= config.MIN_TESTS_FOR_EVAL` (`3`), while all tiles still participate in training and regional pooling. Display tiers from `config.quality_level()` (`Fair` below 100 Mbps, `Good` at 100 Mbps and above) are never used to score or rank models.

## Regional pooled-tile evaluation (primary workflow)

Orchestrated by `_train()` in `src/speedmap/training.py` (via `train_baselines()` or `train_regional()`), calling `evaluate_baselines()` and `summarise_predictions()` in `src/speedmap/evaluation/cv.py`.

1. **Input validation:** Requires `data/processed/hanoi_tiles.csv` with unique `quadkey`s, valid schema (`validate_training_table()`), all rows inside the 12-district boundary (`require_study_area()`), and finite non-negative `theory_mbps` when `include_physics=True`.
2. **Per-fold fitting and OOF prediction:**
   - Each fold trains on 4 blocks-groups and predicts all held-out tiles in the 5th fold.
   - Training weights are `tests` for `knn` and `config.WEIGHT_COLUMN` (`sample_weight`, equal to `sqrt(tests)`) for `random_forest`, `hybrid`, `physics_only`, and `xgboost_only`.
   - Held-out predictions must be 1D, finite, and non-negative, and are written back to their original `row_position` so every tile receives exactly one out-of-fold (OOF) prediction.
   - Per-fold tile metrics are computed on held-out rows with `tests >= 3`.
3. **500 m area-level scoring (`area_level_scores()` in `src/speedmap/evaluation/area.py`):**
   - Builds a haversine `BallTree` over measured tile centres using `radius_m = config.AREA_RADIUS_M` (`500`).
   - Treats every tile centre as a simulated map click, gathers all measured tiles within 500 m, and retains circles with total `tests >= 30` (`min_tests=30`).
   - Pools measured targets and OOF predictions separately using the test-weighted log mean: `expm1(sum(tests * log1p(speed)) / sum(tests))`.
   - Computes `area_mae_mbps`, `area_rmse_mbps`, `area_r2_mbps`, and `area_bias_mbps` with equal weight per qualifying circle, plus `area_n_areas` and `area_share_of_clicks_evaluated`.
4. **Model selection (`summarise_predictions()`):** Candidates are sorted ascending by `["area_mae_mbps", "area_rmse_mbps", "model"]` — lowest regional MAE wins, with ties broken by lowest regional RMSE and then alphabetical model name.
5. **Conformal intervals for `hybrid`:** Inside each fold, `split_calibration()` in `cv.py` holds out `config.CALIBRATION_SHARE = 0.2` of the training `block_id`s (`seed=fold`), fits a separate `HybridModel` on the remaining training blocks, calibrates `ConformalInterval(level=0.80)` (`src/speedmap/models/conformal.py`) using absolute residuals `|y_true - y_pred|` at rank `ceil((n + 1) * level)`, and logs tile-level `coverage` and `interval_width` on the fold's held-out rows in `fold_metrics.csv`. These intervals are separate from model-selection predictions and are not served by the web API.
6. **Out-of-fold vs. in-sample reporting:** After CV, all candidates are fitted on 100% of `hanoi_tiles.csv` and scored on those same tiles (`evaluation = "in_sample"`) into `final_fit_summary.json` to expose overfitting. In-sample scores play no role in selection.
7. **Saved evidence (`artifacts/reports/regional/<run>/` with `LATEST` pointer):**
   - `summary.csv`: pooled OOF tile and 500 m regional metrics ordered by selection rank.
   - `fold_metrics.csv`: per-fold tile metrics, row counts, and `hybrid` conformal interval metrics.
   - `out_of_fold.csv`: row-aligned OOF predictions (`fold`, `row_position`, `quadkey`, coordinates, `block_id`, `tests`, target, and each candidate's prediction).
   - `final_fit_summary.json`: all-data in-sample metrics.
   - `manifest.json`: selected winner, model settings, SHA-256 input fingerprints, and `sklearn_version`.

## Standalone tile-quarter cross-validation

The scripts `src/speedmap/cli/train_knn.py`, `train_random_forest.py`, `train_xgboost_only.py`, `train_hybrid.py`, and `train_physics_only.py` evaluate each model independently on `data/processed/hanoi_train.csv` (tile-quarter rows):

- Uses 5-fold `GroupKFold` on `block_id` and scores test rows with `tests >= config.MIN_TESTS_FOR_EVAL` (`3`).
- Writes per-fold metrics to `artifacts/reports/cv_<model>.csv` and the all-row in-sample check (`final_fit_row()`) to `artifacts/reports/final_fit_<model>.json`.
- Saves the all-row fit under `artifacts/models/<model>/<run>/` with the mean fold metrics stored in model metadata.
- Note: in `train_knn.py`, `evaluate_knn()` defaults to `n_neighbors=5`, whereas the saved `final_model = KNNBaseline()` uses `n_neighbors=10`.
- These scripts do not compute 500 m regional metrics and do not create or update the Web UI's `regional` bundle.

## MLOps monitoring & promotion gate (Group Task 3)

Configured via `dvc.yaml` and `params.yaml` across quarterly batches (`data/mlops/batches/`):

1. **Monitor (`src/speedmap/mlops/monitor.py`):**
   - **Drift:** Computes Population Stability Index (`psi()`, 10 reference-quantile bins) and two-sample Kolmogorov-Smirnov (`ks_2samp`) p-values for every model feature and `download_mbps`. A feature drifts at `psi >= 0.2` (`psi_threshold`), and dataset drift triggers when `>= 30%` (`max_drifted_share`) of features drift.
   - **Live performance:** Scores the current production model (if any) on the new quarter's rows with `tests >= 3` and compares `live_mae` to the promoted `cv_mae` (`degraded` if `mae_ratio > 1.15`, i.e. `1 + max_mae_increase`).
   - Sets `retrain_needed = true` if there is no production model, the new quarter has not been trained on, dataset or target drift occurred, or live performance degraded.
2. **Train (`src/speedmap/mlops/train.py`):**
   - Runs 5-fold spatial `GroupKFold` (`block_id`) for the candidate (`xgboost_only` by default), `knn`, and training-fold `median` baselines on rows with `tests >= 3`.
   - In every fold, also fits a second copy of the candidate *without* the newest quarter to predict the same held-out tiles of the newest quarter (`predicted_without_new`).
3. **Evaluate (`src/speedmap/mlops/evaluate.py`):** Approves promotion (`promote = true`) only if all three gates hold:
   - `retrain_needed`: monitoring flagged a reason to retrain.
   - `beats_baselines`: candidate OOF MAE is lower than both `knn` and `median` OOF MAE.
   - `new_data_does_not_hurt`: on held-out tiles of the new quarter (`tests >= 3`), `candidate_new_quarter_mae <= without_new_data_mae * 1.02` (`promotion.max_mae_ratio`).
4. **Promote (`src/speedmap/mlops/promote.py`):** Registers the candidate to `artifacts/mlops/registry/` only when `evaluate` passes and `training_data_sha256` differs from the active production model card.

## Group Task 2 TensorFlow holdout

`src/speedmap/cli/group_task_model.py` runs a separate neural-network workflow on tile-quarter data (`data/processed/hanoi_train.csv` or `data/ci/hanoi_train.csv`):

- `spatial_split()` holds out 20% of unique 2 km `block_id`s (`SEED = 42`).
- Trains a Keras MLP on `log1p(download_mbps)` with `sample_weight` and 20% internal validation split (`EarlyStopping`).
- Evaluates on held-out rows with `tests >= 3`, reporting MAE, RMSE, R² (Mbps), R² (log speed), and percentage improvement over the training-median baseline to `metrics.txt` and `model_results.png`.
- Its split and metrics are independent of the regional app bundle and Web UI.

## Key limitations and evaluation-vs-inference gap

- **Model-selection CV, not an independent holdout:** Spatial `GroupKFold` prevents the same `block_id` from appearing in both train and test, but adjacent 2 km blocks can fall into opposite folds (no spatial exclusion buffer), and overlapping 500 m circles can combine OOF predictions from different fold models.
- **Measured centres vs. sparse-area grid sampling:** `area_level_scores()` evaluates only measured Ookla tile centres. At inference time, `AreaSampler` (`src/speedmap/inference/area.py`) adds a 300 m grid (`weight = 1.0`) whenever fewer than `AREA_MIN_TILES = 5` measured tiles fall within 500 m; those synthetic grid points have no ground truth and are not covered by regional evaluation metrics.
- **Historical pooling, not forecasting:** Evaluating on `hanoi_tiles.csv` estimates typical speed pooled over the latest four quarters rather than future-quarter forecasting, live congestion, or operator-specific performance.

## Related docs and verification

- [Regional training, evaluation and results](training.md)
- [Models and how they work](models.md)
- [Retraining and monitoring pipeline (Group Task 3)](mlops.md)
- [Training data contract](data_contract.md)

Run the unit tests covering area scoring, spatial CV, and baseline evaluation:

```sh
python -m pytest tests/test_area.py tests/test_regional_training.py tests/test_knn.py tests/test_random_forest.py -q
```
