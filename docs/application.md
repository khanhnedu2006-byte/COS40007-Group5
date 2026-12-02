# Application development and model handoff

For setup, use [Fetch and prepare data](fetching_data.md), [Run and evaluate models](training.md), and [Run the Web UI](running_web_ui.md). The default `actual` service selects a registered regional model, otherwise recorded-data mode. Explicit demo mode uses simulated speeds and local towers when available. Simulated results are never represented as measured performance.

## Local run

On Windows, double-click `demo.bat` for simulated predictions or `start.bat` for actual mode (registered model or recorded data). `scripts/launch.cmd` prefers this computer's Python (`py -3`, `python` or `python3`) and calls the shared `src/speedmap/cli/launch.py` manager. A working `.venv` interpreter is a fallback when those commands are unavailable. The manager validates the environment's original Python version, base interpreter, architecture and project location. A broken or incompatible environment is preserved under `.venv.backup-<timestamp>/`, then recreated with the selected interpreter.

Setup ensures pip is present and upgrades pip, setuptools and wheel before installing `requirements-app.txt` (demo) or `requirements-model.txt` (real model), then installs the shared package. It runs `npm ci` when needed. Backend cache keys include the Python runtime and absolute project location; frontend keys also include Node and the operating system/architecture. Copied cache files therefore cannot skip setup on a different project location or runtime.

The launcher starts Python and Node directly, waits for `/api/health` through both ports, checks the requested prediction mode and opens the browser. Press Enter in its console to stop its own services. Ready services can be reused, but a running demo backend cannot be reused as model mode. Port conflicts and failed model readiness produce errors; logs are written to `.run/`. The launchers require Python and Node/npm to be installed first. Model files and matching processed data come from the regional training workflow.

For a startup/cleanup smoke check without opening a browser, run `python -m speedmap.cli.launch demo --smoke-test`. A real-model check is `python -m speedmap.cli.launch model --smoke-test` once artifacts are available. The checks use the normal local ports and leave reused services running.

### Manual startup

Use 64-bit Python 3.11+ (including 3.14.7) and Node 22.13+ (the application lint tool requires a recent Node version). Application CI covers Python 3.11 on Linux and 3.14.7 on Windows. The separate TensorFlow training workflow retains Python 3.11; a real model must still have compatible estimator dependencies.
From the repository root, activate your virtual environment, then:

```powershell
python -m pip install -r requirements-dev.txt
python -m pip install -e . --no-deps
python -m uvicorn speedmap.api.main:app --reload
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Manual startup defaults to actual mode; set `SPEEDMAP_MODE=demo` explicitly for a data-free demo. Visit http://127.0.0.1:5173. Vite proxies `/api` to `127.0.0.1:8000`. Both development servers bind locally. Port 5173 is strict, so an existing process gives a clear error instead of silently switching ports. `/api/health` reports readiness and operating mode; `/docs` exposes the typed API.

The default Signal focus basemap uses Stadia Maps' Alidade Smooth raster style, with fewer points of interest and muted roads so prediction results stand out. The optional Detailed streets style uses standard OpenStreetMap tiles. Both styles require internet access. Fonts load separately from Google Fonts, with system fonts as a fallback. If tiles fail, the application shows a message and the local prediction API remains usable. Neighbourhood shortcuts and coordinate entry also provide alternatives to clicking the map. Location access is requested only when the user clicks the location button.

Tower markers and the three nearest tower connections are hidden by default. Enable them under Layers when inspecting the infrastructure behind a prediction. The selected location is coloured by its download-quality category; these colours represent predicted mobile speed, not a measured radio signal in dBm. The demo label remains visible on simulated results.

Stadia Maps permits keyless browser development on `localhost` and `127.0.0.1`, subject to development rate limits. Before public hosting, configure its domain authentication or choose another basemap provider; see the [Stadia authentication guide](https://docs.stadiamaps.com/authentication/). The original OpenStreetMap style remains available under Layers. Basemap URLs and attribution are defined in `frontend/src/basemaps.js`.

The explorer is limited to Hanoi: panning is bounded to the city envelope, zoom cannot go below level 10, and neighbouring provinces are muted outside the administrative polygon. Coordinate entry, map clicks and browser location are checked against that polygon before requesting a prediction or moving the view; the backend independently repeats validation. Browser location outside Hanoi displays a message and leaves the map in Hanoi.

The Leaflet scene is isolated from form and panel state so typing cannot redraw the towers. Tower groups are clustered at every zoom level and only mounted near the viewport. Tile requests are restricted to the Hanoi envelope, with a small buffer and no intermediate zoom requests. Programmatic location changes are immediate; map filters and backdrop blur are avoided to reduce rendering work.

## Switch to the team's trained model

Train using the [regional training workflow](training.md), then supply these matching artifacts:

- `artifacts/models/regional/<run>/model.joblib`, `metadata.json`, and `LATEST` unless a run is pinned.
- The processed `hanoi_towers.csv`, `hanoi_cells.csv`, `hanoi_tiles.csv`, and `hanoi_train.csv` used for that run (the canonical regional bundle and these four matching CSVs are tracked in Git).
- The checked-in Hanoi boundary and context grid. Keep the training inputs together; their SHA-256 fingerprints are recorded in model metadata and the report manifest, and canonical input fingerprints are checked when loading the model.
- A compatible Python/scikit-learn runtime; use the scikit-learn version recorded in metadata. Baseline serving uses `requirements-app.txt`; the model requirements file also retains the separate hybrid project's XGBoost dependency.

The [API contract](api_contract.md) describes the regional bundle. The adapter loads it once, uses the shared feature builder and pooled tiles as the sampling/activity source, and smoke-tests a regional prediction at the city centre. Missing artifacts, incompatible feature columns or invalid outputs keep the service unavailable. The baselines exclude physics. Restart after changing artifacts or environment settings.

In PowerShell, before starting the backend:

```powershell
$env:SPEEDMAP_MODE = 'model'
$env:SPEEDMAP_MODEL_NAME = 'regional'
$env:SPEEDMAP_MODEL_RUN = '20261127-150717' # Replace with the actual approved run ID.
python -m uvicorn speedmap.api.main:app --reload
```

Pin the agreed run explicitly. Without `SPEEDMAP_MODEL_RUN`, the existing registry's `LATEST` file is used; that file marks the latest saved run, not an independently approved champion. Champion promotion and artifact/data compatibility remain a coordination point with the model owner. Restart the backend after changing the artifact or environment settings.

To return to demo mode, set `$env:SPEEDMAP_MODE = 'demo'` and restart.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SPEEDMAP_MODE` | `actual` | Registered model if available, otherwise recorded data; explicit `data`, `demo`, and strict `model` modes are also available. |
| `SPEEDMAP_MODEL_NAME` | `regional` | Saved model directory. |
| `SPEEDMAP_MODEL_RUN` | unset | Specific run; otherwise registry `LATEST`. |
| `SPEEDMAP_CORS_ORIGINS` | localhost and 127.0.0.1 on port 5173 | Comma-separated allowed development origins. |

## Application checks

From the root:

```powershell
python -m pip install -r requirements-dev.txt
python -m ruff check src/speedmap/api src/speedmap/inference src/speedmap/cli/launch.py tests/test_api.py tests/test_predictor.py tests/test_launcher.py
python -m pytest tests/test_api.py tests/test_predictor.py tests/test_launcher.py tests/test_boundary.py tests/test_features.py tests/test_context.py tests/test_artifacts.py tests/test_regional_training.py tests/test_area.py tests/test_knn.py tests/test_random_forest.py -q
```

From `frontend/`:

```powershell
npm run lint
npm run build
npx playwright install chromium
npm run test:e2e
```

Browser tests start local servers automatically unless they are already running. Use demo mode when reusing a running backend. Tests cover desktop and mobile, neighbourhood predictions, coordinate validation, direct map clicks, layers, the project dialog, reconnection, and changing selections while an earlier request is pending. Tests block third-party fonts and map requests so external outages cannot fail the application checks.

The saved-model adapter is tested using serialized test estimators and real shared spatial features. These tests establish the interface, not the eventual model's prediction accuracy. The full repository test suite also covers physics and hybrid models; application CI runs the focused checks listed in its workflow.

## Docker and CI

`docker compose up --build` builds the FastAPI backend and React frontend, serves the frontend through Nginx at http://127.0.0.1:8080, and proxies `/api` to the backend. Both services have health checks; only local interfaces are published. The default stack uses actual mode and mounts local processed/interim data and models. Set `SPEEDMAP_MODE=demo` to run without data. Stop it with `docker compose down`.

The image installs the package in editable form and uses `/app` as its default data root. It includes the checked-in reference files and installs `requirements-model.txt`. Raw data and model artifacts are excluded from the build context; Compose already mounts local models, interim data, and processed data read-only at `/app/artifacts/models`, `/app/data/interim`, and `/app/data/processed`. A real model still needs compatible estimator versions and matching inputs. The provided Compose configuration does not forward `SPEEDMAP_ROOT`.

`.github/workflows/application.yml` runs Python lint, application/interface tests, notebook-output checks, frontend lint/build, desktop/mobile browser flows, and a Docker Compose smoke test. It is separate from the original TensorFlow training workflow. No deployment or public hosting is configured yet.

Requests and predictions are logged as JSON through Uvicorn, including endpoint, status, duration, clicked coordinates and model version. Model monitoring, quarterly back-tests and retraining belong to the model owner's workflow; the service exposes the information needed to integrate them later.


## Cross-platform XGBoost snapshots

Some published joblib bundles contain XGBoost training RNG state that cannot be restored by a different platform's C++ runtime. The artifact loader first uses normal joblib loading. Only an XGBoost `input stream corrupted` failure triggers a scoped inference loader that replaces the serialized RNG state with local runtime state and retries. Trained trees, parameters, metadata, and the artifact file itself remain unchanged. Other corruptions still fail startup.

This fallback is for inference, not resuming an exact training checkpoint. Use the original compatible training environment for checkpoint continuation. The loader logs when the fallback is used, and needs joblib 1.6 or later. No retraining or change to the selected model is required for the affected published bundle.
