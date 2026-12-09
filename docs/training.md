# Regional baseline training and evaluation

The study area is the union of Hanoi’s 12 former urban districts, based on 2020 district boundaries. Feature preparation and all current training and spatial evaluation must use tiles inside this polygon. Earlier comparisons below used the full Hanoi administrative area and are historical; they do not measure the current study area. Rebuild features and retrain after changing the boundary.

For an overview of each candidate, see [Models](models.md).

## Prerequisites

Use the Python environment from [Fetch and prepare data](fetching_data.md). With it active, install `python -m pip install -r requirements-dev.txt` and `python -m pip install -e . --no-deps`. Baseline commands do not require TensorFlow or the Intel scikit-learn extension; the full five-model comparison and XGBoost/hybrid standalone trainers require `requirements-model.txt`. Raw data (`data/raw/*`) is excluded from Git, while the canonical interim/processed tables (`hanoi_towers.csv`, `hanoi_cells.csv`, `hanoi_tiles.csv`, `hanoi_train.csv`), saved models, and CV/regional reports are tracked in Git so a fresh clone can serve or retrain without re-fetching raw inputs unless rebuilding from scratch.

The required prepared files are `hanoi_tiles.csv`, `hanoi_towers.csv` and `hanoi_cells.csv`, plus the checked-in boundary/context grid. Run commands from the repository root. Activate `.venv` on Linux/macOS or `.venv\Scripts\Activate.ps1` in PowerShell, or use that environment's Python executable directly.

## Reproduce a run

Install the application/development requirements and the editable package. From the root, with that Python environment active:

```sh
python -m speedmap.cli.run_pipeline --step towers
python -m speedmap.cli.run_pipeline --step features
python -m speedmap.cli.train_baselines
```

The first two steps rebuild generated data from local raw inputs: Ookla mobile tiles, OpenCelliD cells, optional OSM masts, the boundary and context grid. They do not download inputs. `python -m speedmap.cli.run_pipeline --step baselines` is an equivalent training entrypoint. Run `python -m speedmap.cli.run_pipeline --step features --include-physics` followed by `python -m speedmap.cli.run_pipeline --step hybrid` to compare all five models and save the regional winner. `--step all` also builds physics features and runs this comparison.

Feature generation skips physics by default for the regional baselines and prints an informational message. The `theory_mbps` column remains empty to preserve the shared table schema; it is excluded by both models. Baseline training and serving do not require physics calculations. The full comparison requires `python -m pip install -r requirements-model.txt` for XGBoost and rebuilding features with `--include-physics`; training rejects missing or invalid theory values.

The training table is `data/processed/hanoi_tiles.csv`, containing one observation per tile pooled over the latest four available quarters. For each tile, download is `expm1(sum(tests * log1p(speed)) / sum(tests))`. Preserve quadkeys as strings. All tiles, including those with few tests, participate in training and out-of-fold regional pooling.

## Models and preprocessing

- KNN uses 25 distinct geographic neighbours, inverse-distance neighbour weights (`weights="distance"`), and haversine distance. Repeated coordinates are combined using test-count-weighted targets within the training partition.
- Random Forest uses 300 trees, minimum five samples per leaf, seed 42, and all shared features except `theory_mbps`. Training weights are `sqrt(tests)`.
- Missing optional context values use training-fold medians. Entirely missing columns are retained and filled with zero. The fitted imputer is saved with Random Forest and reused during inference. Required non-context features must be finite.
- Neither model needs physics. Neither uses target speeds from neighbouring tiles as input features. Device-count/activity features use the full pooled sampling table; this evaluation assumes those unlabeled counts and static context are available at prediction time. It does not simulate completely unobserved infrastructure or future quarters.

## Out-of-fold evaluation

Use five identical `GroupKFold` splits for both models, grouping by 2 km `block_id`. Every tile is held out once. Predict **all** held-out rows and write their values back to their original row positions. Never score predictions from the model fitted on all data.

Tile metrics use held-out rows with at least three tests. Regional metrics call `area_level_scores(tiles, out_of_fold_predictions)` on the complete aligned vectors. Each tile centre acts as a click: collect measured tile centres within 500 m, then compute the test-weighted log mean of actual speeds and, separately, predicted speeds. Only circles with at least 30 total tests are scored. Each qualifying circle has equal influence on the reported metric; test counts weight pooling within it.

MAE and RMSE use scikit-learn's `mean_absolute_error` and `root_mean_squared_error`, in Mbps. Reports also include R² (`r2_score`; NaN for a constant target), median absolute error and bias (mean prediction minus measurement; negative means under-prediction). Quality levels (Fair below 100 Mbps, Good at 100 Mbps and above) are only used for display and the dataset tier column; they are not used to score models. Support coverage is a project-specific calculation.

Select the lowest regional MAE; ties prefer lower regional RMSE, then the model name in alphabetical order. Fit that model on all pooled tiles using the same settings. There is no hyperparameter search in this comparison.

The full comparison also evaluates the hybrid 3GPP/XGBoost model and physics-only and XGBoost-only ablations. Both XGBoost models train directly in linear Mbps with regularised shallow trees (`max_depth=3`, `n_estimators=250`, `learning_rate=0.03`); the hybrid first calibrates `log1p(theory_mbps)` with Ridge regression and learns the linear-Mbps residual from that prior. Theoretical speed uses the configured common tower assumptions, not measured network parameters. Missing context features are handled by XGBoost. Each hybrid fold separately reserves training blocks for conformal calibration and reports tile-level coverage and width on held-out tiles. These intervals do not establish regional coverage and are not returned by the app. The model-selection predictions use all training blocks in each fold, while interval metrics use the separately fitted calibration model.

All candidates are fitted on the pooled training data and saved together in the regional bundle. The web explorer lists those available candidates in its model picker; changing it refreshes the current location and affects only that browser request. Older single-model bundles show only their saved model. Rebuild physics-enabled features and run the hybrid training step to make all five choices available.

The all-model winner is saved as a `regional_model` bundle and the app computes physics at inference only if its selected model needs it. Older `regional_baseline` bundles remain supported. The baseline-only command still compares only KNN and Random Forest.

## Artifacts and provenance

Models are saved to `artifacts/models/regional/<run>/` (and `artifacts/models/<model>/<run>/` for standalone runs), with `model.joblib`, `metadata.json`, and a parent `LATEST` pointer. All saved models under `artifacts/models/` and the four canonical interim/processed CSVs (`data/interim/hanoi_towers.csv`, `data/interim/hanoi_cells.csv`, `data/processed/hanoi_tiles.csv`, `data/processed/hanoi_train.csv`) are tracked in Git, while raw downloads (`data/raw/*`), `data/interim/ookla_clean.csv`, and legacy `data/processed/5g_train.csv` remain excluded.

Evidence is saved to `artifacts/reports/regional/<run>/` and `artifacts/reports/cv_<model>.csv`. Those evaluation reports are tracked in Git, while exploratory PNG plots under `artifacts/reports/` remain ignored:

- `fold_metrics.csv`: held-out tile metrics and row counts for each fold/model.
- `out_of_fold.csv`: row position, quadkey, coordinates, block, tests, measured target, fold ID, and each model's prediction. Read with `dtype={"quadkey": str}`.
- `summary.csv`: pooled held-out tile metrics and regional metrics (`evaluation = out_of_fold`), ordered by selection criteria. A mean of fold metrics may differ from the pooled metric because fold sizes differ.
- `final_fit_summary.json`: the same columns for each all-data model scored on its own training tiles (`evaluation = in_sample`). Optimistic by construction; compare it with `summary.csv` to see overfitting. It plays no part in selection.
- `manifest.json`: selected model, settings for both candidates, training period, scikit-learn version and SHA-256 fingerprints of available input files. The same provenance is embedded in model metadata. The shared registry also records canonical data fingerprints and verifies them at model startup to reject stale inputs. The report directory has its own `LATEST` pointer.

Use a compatible runtime, including the recorded scikit-learn version, to load joblib artifacts. Supply the matching processed tiles, towers, cells and context grid when serving them. Pin the run with `SPEEDMAP_MODEL_RUN` and restart the API after changing it.

## Current 12-district comparison: 500 m

Run `20261209-185654` compared all five models on 852 pooled tiles (803 with at least three tests are scored at tile level). Random Forest was selected with regional MAE **28.88 Mbps** and RMSE **37.39 Mbps** (R² 0.207, bias -0.74 Mbps). The 549 qualifying circles represent **64.44%** of tile-centred circles. Models are scored only on download speed in Mbps; quality levels play no part in selection.

Each model has two sets of numbers. **Out-of-fold (CV)** predictions come from models that never saw the tile's spatial block, so they are the honest estimate and the only ones used for selection. **In-sample (fit)** numbers score the final all-data model on the same tiles it was trained on (`final_fit_summary.json`). They are optimistic by construction, and a large gap between the two shows overfitting. Bias is the mean signed error (negative means under-prediction).

Regional (500 m circles, 549 evaluated):

| Model | CV MAE | CV RMSE | CV R² | CV bias | Fit MAE | Fit RMSE | Fit R² |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `random_forest` | 28.88 | 37.39 | 0.207 | -0.74 | 15.78 | 21.89 | 0.728 |
| `xgboost_only` | 29.38 | 38.14 | 0.175 | -1.77 | 20.57 | 26.53 | 0.601 |
| `hybrid` | 29.62 | 38.25 | 0.170 | -1.19 | 20.76 | 26.72 | 0.595 |
| `knn` | 30.80 | 40.30 | 0.079 | -8.26 | 0.00 | 0.00 | 1.000 |
| `physics_only` | 121.41 | 155.67 | -12.750 | -38.15 | 121.41 | 155.67 | -12.750 |

Tile level (tiles with at least three tests; MAE, RMSE, median absolute error and bias in Mbps):

| Model | CV MAE | CV RMSE | CV R² | CV median AE | CV bias | Fit MAE | Fit RMSE | Fit R² |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `random_forest` | 33.11 | 44.50 | 0.286 | 25.64 | 0.62 | 21.44 | 32.25 | 0.625 |
| `xgboost_only` | 33.49 | 45.26 | 0.262 | 26.07 | 0.17 | 24.77 | 33.62 | 0.593 |
| `hybrid` | 33.79 | 45.46 | 0.255 | 27.33 | 0.61 | 24.93 | 33.79 | 0.588 |
| `knn` | 35.69 | 47.51 | 0.186 | 27.83 | -0.83 | 0.00 | 0.00 | 1.000 |
| `physics_only` | 113.70 | 148.44 | -6.941 | 95.58 | -39.48 | 113.70 | 148.44 | -6.941 |

These are spatial out-of-fold model-selection estimates, not independent holdout results.

## Standalone tile-quarter model CV

Each of the five models also has a standalone tile-quarter CV and training script (with corresponding `speedmap-train-*` console scripts in `pyproject.toml`):

```sh
python -m speedmap.cli.train_knn
python -m speedmap.cli.train_random_forest
python -m speedmap.cli.train_xgboost_only
python -m speedmap.cli.train_hybrid
python -m speedmap.cli.train_physics_only
```

Each script reads `data/processed/hanoi_train.csv` (6,232 tile-quarter rows inside the 12-district study area), runs five spatial `GroupKFold` splits grouped by `block_id` scoring test rows with `tests >= 3`, writes `artifacts/reports/cv_<model>.csv` (`fold,model,train_rows,test_rows_scored,mae,rmse,r2,median_ae,bias`), writes the in-sample report `artifacts/reports/final_fit_<model>.json`, and saves the all-row fit under `artifacts/models/<model>/<run>/` with a `LATEST` pointer. These evaluate tile-quarter data rather than 500 m pooled regions and do not create or update the Web UI's `regional` bundle.

| Model | Run ID | CV MAE (Mbps) | CV RMSE (Mbps) | CV R² | CV median AE (Mbps) | CV bias (Mbps) | Fit MAE | Fit RMSE | Fit R² | Reports |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `knn` | `20261209-185702` | 51.91 | 69.57 | 0.065 | 42.13 | -5.80 | 42.72 | 59.24 | 0.329 | `artifacts/reports/cv_knn.csv`, `final_fit_knn.json` |
| `random_forest` | `20261209-185715` | 51.24 | 68.79 | 0.086 | 41.92 | -1.43 | 42.73 | 59.02 | 0.334 | `artifacts/reports/cv_random_forest.csv`, `final_fit_random_forest.json` |
| `xgboost_only` | `20261209-185721` | 50.95 | 68.61 | 0.091 | 42.01 | -2.32 | 47.16 | 64.05 | 0.216 | `artifacts/reports/cv_xgboost_only.csv`, `final_fit_xgboost_only.json` |
| `hybrid` | `20261209-185724` | 51.02 | 68.69 | 0.089 | 41.62 | -2.47 | 47.23 | 64.06 | 0.216 | `artifacts/reports/cv_hybrid.csv`, `final_fit_hybrid.json` |
| `physics_only` | `20261209-185726` | 122.34 | 161.76 | -4.083 | 97.89 | -43.10 | 122.33 | 162.14 | -4.023 | `artifacts/reports/cv_physics_only.csv`, `final_fit_physics_only.json` |

CV columns are means over the five spatial folds; Fit columns score the all-row model on its own 5,442 scored tile-quarter rows (in-sample, optimistic). Both use download speed in Mbps only.

## Historical baseline comparison: 500 m

The two historical sections below were produced when quality levels were Poor, Fair, Good and Excellent, and their accuracy percentages use that scheme. They are kept as a record and are not comparable with current results, which report MAE, RMSE and related numeric metrics only.

Historical run `20261111-152722` reran the five identical spatial folds on the same 5,212 pooled tiles and refitted the selected winner. The scoring radius is **500 m**; the 2 km CV blocks, model settings, data, and 30-test minimum are unchanged.

- **Random Forest selected:** regional MAE **33.539987 Mbps**, exact-quality accuracy **69.5438%**, within-one-level accuracy **99.2602%**.
- **KNN:** regional MAE **35.955053 Mbps**, exact-quality accuracy **68.1874%**, within-one-level accuracy **98.5203%**.
- **Support:** **811 / 5,212 regions (15.5602%)** meet the evaluation threshold. Majority-quality baseline: **68.6806%** on those regions. The small margin over the majority baseline limits what exact-category accuracy alone demonstrates.

Tile-centre spacing is at least approximately **569 m** in the current data. A 500 m circle centred on a measured tile therefore contains just that one measured tile. Arbitrary UI centres can include several tiles; at Hoàn Kiếm the current model samples three measured centres and nine grid points. The unchanged sparse-area rule adds a 300 m grid whenever fewer than five measured centres lie within the circle. This produces nine grid points for a 500 m circle, including its centre. Evaluation has targets only at measured centres and does not validate those extra grid samples.

Changing this radius changes regional pooling and model selection, not the per-tile training inputs. Refitting is not inherently necessary just to pool at another radius, but the old 1.5 km metrics do not apply. Here the 500 m comparison selected a different winner, so the final Random Forest was fitted and saved in a new bundle with `area_radius_m=500`. Old runs keep their saved radius when explicitly pinned. Restart the API and clear any old `SPEEDMAP_MODEL_RUN` pin to load the new `LATEST` run.

The 500 m output is more local, but does not establish finer ground-truth resolution or change KNN's ten-neighbour search. Coverage and eligible regions differ from the 1.5 km evaluation, so the accuracy percentages are not directly comparable.

## Historical comparison: 1.5 km, 11 November 2026

Run `20261111-133102` used **5,212 tiles**, pooled over **2025 Q4–2026 Q3**, in **831 spatial blocks**. Of the tile-centred circles, **4,175 (80.10%)** met the 30-test requirement.

- **KNN selected:** regional MAE **20.797954 Mbps**, regional quality accuracy **73.8443%**. Tile MAE **52.279081 Mbps**, RMSE **71.740475 Mbps**, quality accuracy **53.4152%**.
- **Random Forest:** regional MAE **24.033741 Mbps**, regional quality accuracy **63.2575%**. Tile MAE **49.452430 Mbps**, RMSE **67.486507 Mbps**, quality accuracy **53.4452%**.
- Regional majority baseline: **56.5269%**. Both models were within one quality level on **100%** of evaluated circles; this coarse metric should be read alongside MAE and exact-category accuracy.

## Interpretation and limits

These are spatial out-of-fold **model-selection estimates**, not independent final holdout results. Spatial blocks prevent sharing the same block between train and test, but adjacent blocks can cross folds. Overlapping circles share observations, and a circle can combine out-of-fold predictions made by different fitted models. Results therefore do not measure generalization to an entirely unseen region with a spatial exclusion buffer.

Evaluation uses measured tile centres only. Sparse production circles add grid samples, which have no measured targets and are not covered by the regional accuracy claim. Sampling weights describe where tests were observed, not uniform population or land-area coverage. Excluded low-support circles may perform differently. The four-quarter pool estimates typical recent performance rather than future-quarter forecasting, live network load, or a particular operator's service. No calibrated regional uncertainty interval is supplied.

## Run the trained model and repeat evaluation

The training command evaluates first, then saves the all-data fit; rerun `python -m speedmap.cli.train_baselines` to repeat the comparison and create a new model/report run. Training-set (in-sample) scores are saved separately as `final_fit_summary.json`, never substituted for the OOF report. Inspect `summary.csv` for regional metrics and `out_of_fold.csv` for individual held-out predictions and fold IDs.

Start `python -m speedmap.cli.launch model` or follow [Run the Web UI](running_web_ui.md). `actual` mode also selects the registered regional model when present; `data` mode displays recorded regional measurements without evaluating a trained model. Data mode's observed averages are not a CV accuracy report.

Regression checks, with the Python environment active:

```sh
python -m pytest tests/test_regional_training.py tests/test_knn.py tests/test_random_forest.py tests/test_area.py tests/test_features.py tests/test_predictor.py -q
```

The separate `speedmap.cli.group_task_model` TensorFlow/Group Task 2 exercise consumes tile-quarter rows and writes `metrics.txt` and `model_results.png`; it does not create the regional app bundle or the spatial OOF comparison described here. Its `python -m speedmap.cli.group_task_model --check-data` validates inputs without TensorFlow. `python -m speedmap.cli.group_task_model --data-file data/ci/hanoi_train.csv --check-data` also checks the committed CI snapshot manifest. Refresh that snapshot with `python -m speedmap.cli.sync_ci_data` when intentionally updating the canonical data. The five standalone tile-quarter CV scripts (`train_knn`, `train_random_forest`, `train_xgboost_only`, `train_hybrid`, `train_physics_only`) likewise do not select or save the app's `regional` bundle.

If you need to reproduce the separate TensorFlow exercise, use a compatible Python 3.11 environment, install its TensorFlow dependency, then run:

```sh
python -m pip install tensorflow
python -m speedmap.cli.group_task_model --check-data
python -m speedmap.cli.group_task_model
```

That exercise's split and metrics are separate from the spatial regional comparison. Its outputs do not replace `area_level_scores` on spatial out-of-fold predictions, and its trained network is not loaded by the regional Web UI.

## Standard scikit-learn runtime

The project uses standard `scikit-learn` everywhere; `scikit-learn-intelex` and `patch_sklearn()` calls have been removed from dependencies and training scripts. Benchmarks with `scikit-learn` 1.9.1 and `scikit-learn-intelex` 2026.2.0 confirmed that both `KNNBaseline` (haversine metric with BallTree) and `RandomForestBaseline` (weighted training with bootstrapping) fell back to stock `scikit-learn` while `patch_sklearn()` added ~1.6 s of startup overhead and coupled saved `.joblib` artifacts to Intel runtime dependencies.

The geographic metric and test-count training weights are preserved. If settings change to a supported configuration later and Intel acceleration is re-evaluated, see the [official supported algorithms](https://github.com/uxlfoundation/scikit-learn-intelex/blob/main/doc/sources/algorithms.rst) and [patching guide](https://github.com/uxlfoundation/scikit-learn-intelex/blob/main/doc/sources/patching.rst).
