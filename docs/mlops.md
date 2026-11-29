# Retraining and monitoring pipeline (Group Task 3)

The pipeline retrains the speed model whenever a new Ookla quarter is pushed, checks the
new data for quality problems and drift, measures how the current production model
performs on it, and only replaces the production model when the new one passes a gate.

## Triggers (`.github/workflows/retrain.yml`)

| Trigger | When | What runs |
| --- | --- | --- |
| Data push | A push to `main` that changes `data/mlops/**` (for example `batches.dvc`), `params.yaml`, `dvc.yaml` or the pipeline code | `dvc repro` (only changed stages) |
| Schedule | Every Monday 01:23 UTC (08:23 Hanoi time) | `dvc repro --force` (fresh monitoring report) |
| Manual | Actions > Retrain and Monitor > Run workflow | `dvc repro --force` by default |

After the pipeline the job promotes the candidate if allowed, versions the registry with
DVC, pushes data and models to DagsHub, commits `dvc.lock`, metrics and reports back to
the repository, writes a summary on the run page and opens a GitHub issue for new alerts.

## Data and model versioning (DVC + DagsHub)

| Path | Tracked by | Content |
| --- | --- | --- |
| `data/mlops/batches/` | DVC (`batches.dvc`) | One CSV per Ookla quarter in the training-table schema |
| `artifacts/mlops/data/`, `artifacts/mlops/models/` | DVC pipeline outputs | Combined tables, out-of-fold predictions, candidate model |
| `artifacts/mlops/registry/` | DVC (`registry.dvc`) | `production.joblib`, model card `production.json`, `model_version.txt`, `last_retrain.txt` |
| `artifacts/mlops/metrics/`, `artifacts/mlops/metadata/`, `monitoring/` | Git | Metrics, data version, drift and quality reports, dashboard, logs, alert history |

The DVC remote is `https://dagshub.com/khanhnedu2006-byte/COS40007-Group5.dvc`. The workflow
reads the credentials from the repository secrets `DAGSHUB_USERNAME` and `DAGSHUB_TOKEN`.

## Stages (`dvc.yaml`, parameters in `params.yaml`)

1. **ingest** - combine the batches; the newest quarter is the new data, earlier quarters are the reference.
2. **validate** - data-quality gate on the new quarter: schema, at least 300 rows, at most 2 % missing values,
   no duplicate tile-quarters, download speed 0-2,000 Mbps, tests >= 1, every tile inside the 12-district boundary.
   A failure stops the pipeline and records an alert.
3. **monitor** - drift (PSI with 10 reference-quantile bins and the KS test for every feature and the target;
   a feature drifts when PSI >= 0.2, the dataset drifts when >= 30 % of features drift) and live performance
   (production model MAE on the new quarter vs its MAE at promotion; alert above 1.15x).
4. **train** - XGBoost with 5 spatial folds (2 km blocks, every quarter of a tile in the same fold),
   KNN and median baselines, and in every fold a second model trained without the new quarter.
5. **evaluate** - promotion gate: retraining is needed, the model beats both baselines, and on held-out
   tiles of the new quarter the model trained with the new data is no worse than 1.02x the model trained without it.
6. **report** - `monitoring/reports/monitoring_dashboard.html` and the run summary.

## Run locally

```bash
pip install -r requirements-mlops.txt && pip install -e . --no-deps
dvc remote modify origin --local auth basic
dvc remote modify origin --local user <dagshub-user>
dvc remote modify origin --local password <dagshub-token>
dvc pull
dvc repro
python -m speedmap.mlops.promote
dvc metrics show
```

## Add a new quarter

```bash
cp 2026-4.csv data/mlops/batches/
dvc add data/mlops/batches
dvc push
git add data/mlops/batches.dvc
git commit -m "data(mlops): add 2026-4 Ookla batch"
git push
```
