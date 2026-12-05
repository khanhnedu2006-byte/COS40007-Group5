# Data Contract: `data/processed/hanoi_train.csv`

The feature pipeline produces this tile-quarter table; the five standalone tile-quarter CV scripts (`train_knn`, `train_random_forest`, `train_xgboost_only`, `train_hybrid`, `train_physics_only`), the separate Group Task 2 workflow, and the notebooks consume it. Regional model training and recorded-data mode use the pooled tile table described below.
Change this file and `src/speedmap/config.py` together, and tell the team.

One row = one Ookla tile (about 610 m) in one quarter.

| Column | Type | Description |
|---|---|---|
| quarter | str | e.g. `2025-4` |
| quarter_index | int | increasing time index (year*4 + quarter - 1) |
| quadkey | str | Ookla tile id; keep as string |
| latitude, longitude | float | tile centre |
| download_mbps | float | **target** |
| upload_mbps, latency_ms | float | secondary targets |
| tests, devices | int | number of tests / devices in the tile |
| dist_nearest_tower_m | float | metres to the nearest mobile tower, not capped |
| cells_1km, cells_2km | int | OpenCelliD cells within 1 / 2 km (capacity of the network around the point) |
| operators_1km | int | number of different operators with a cell within 1 km |
| center_km | float | km to Hoan Kiem (urban vs suburban) |
| own_devices | float | log(1 + Ookla devices of the tile containing the point); 0 if no tile |
| devices_1km, devices_2km, devices_5km | float | log(1 + Ookla devices of the other tiles within the radius): how many people use the network there |
| tiles_1km, tiles_2km | int | number of other Ookla tiles within the radius |
| population_500m, population_1km | float | people living within ~500 m / 1 km (WorldPop 2020); NaN until the context grid is built |
| builtup_500m, builtup_1km, trees_1km, cropland_1km, water_1km | float | share of land (0–1) by ESA WorldCover 2021 class |
| elevation_m, slope_deg | float | Copernicus DEM 30 m, averaged to ~100 m |
| roads_km_1km, pois_1km | float | km of major roads (OpenStreetMap) and number of places such as shops, restaurants, offices within ~1 km (Overture Maps places 2026-10-21, 404,637 places; `src/speedmap/cli/fetch_places.py`) |
| towers_500m, towers_1km | int | number of towers within the radius |
| theory_mbps | float | 3GPP theoretical speed; empty when feature generation skips physics |
| sample_weight | float | training weight, e.g. sqrt(tests) |
| block_id | int | 2 km block, used as CV groups |
| quality_level | str | Fair / Good from download_mbps (Fair <100, Good >=100) |

Model input = `config.FEATURE_COLUMNS`. All features are built by `speedmap.features.point_features.PointFeaturizer`
from hanoi_towers.csv, hanoi_cells.csv and hanoi_tiles.csv (activity uses device counts only, never speeds).
The backend must use the same featurizer for clicked points.

Rebuild everything from the raw files: `python -m speedmap.cli.run_pipeline --step towers` then `--step features`.

Only tile centres inside the historical 12-district study area are kept (`data/reference/hanoi_inner_boundary.geojson`). The dissolved 2020 district polygons are from geoBoundaries VNM ADM2, sourced from OCHA ROAP and the Government of Viet Nam (CC BY 3.0 IGO). The study area includes Ba Đình, Bắc Từ Liêm, Cầu Giấy, Đống Đa, Hà Đông, Hai Bà Trưng, Hoàn Kiếm, Hoàng Mai, Long Biên, Nam Từ Liêm, Tây Hồ and Thanh Xuân.

# `data/processed/hanoi_tiles.csv` (one row per tile)

Speeds pooled over the latest `config.POOL_QUARTERS` (4) quarters, weighted by the number of tests.
Less noisy than one tile in one quarter; recommended for training and for the map.

| Column | Type | Description |
|---|---|---|
| quadkey, latitude, longitude | str, float | tile id and centre |
| first_quarter, last_quarter, quarters | str, str, int | quarters that contributed data |
| download_mbps, upload_mbps | float | pooled speed: exp of the test-weighted mean of log(1 + speed), minus 1 |
| latency_ms | float | test-weighted mean latency |
| tests, devices | int | totals over the pooled quarters |
| reliability | str | `low` (< 3 tests), `medium` (3–9), `high` (>= 10) |
| dist_nearest_tower_m, towers_500m, towers_1km, theory_mbps | | same as above |
| sample_weight, block_id, quality_level | | same as above |

# `data/reference/hanoi_context_grid.npz`

Context layers on a 0.001° (~110 m) grid over the Hanoi box: population, builtup, trees, cropland, water, elevation_m,
slope_deg, roads_km, pois. Built by `python -m speedmap.cli.run_pipeline --step context` from the files downloaded by
`python -m speedmap.cli.fetch_context_data`. Small enough to commit; the backend reads it with numpy only.
Windows are squares of ±radius around the point (e.g. "1km" = about 2 km x 2 km).

# `data/interim/hanoi_cells.csv`

OpenCelliD LTE/NR cells (same filter as towers, not merged): latitude, longitude, operator, radio, samples.

# `data/interim/hanoi_towers.csv`

OpenCelliD mobile cells (LTE/NR) inside the study area or within `config.TOWER_BUFFER_KM` (5 km) of its border, merged into towers (~100 m).
Columns: tower_id, latitude, longitude, cells, operators, samples, inside_hanoi, source (`opencellid` or `osm`).
OSM masts (`tower:type=communication`) are added only when more than 200 m from an OpenCelliD tower.
Positions are **estimated from phone measurements** (they cluster along main roads), not official site locations.

# Historical full-Hanoi data snapshot (8 Nov 2026)
Rebuild: `python -m speedmap.cli.run_pipeline --step towers` then `--step features`.
- hanoi_train.csv: 24,679 rows, 6,250 tiles inside Hanoi, quarters 2024-4 to 2026-3
- hanoi_tiles.csv: 5,212 tiles pooled over 2025-4 to 2026-3; reliability low 1,874 / medium 1,710 / high 1,628
- hanoi_cells.csv: 3,317 cells
- hanoi_context_grid.npz: 870 x 730 grid, 9 layers (population total inside Hanoi 8.24 million)
- hanoi_towers.csv: 2,398 towers (2,315 OpenCelliD + 83 OpenStreetMap telecom masts; 2,153 inside Hanoi). Column `source` tells them apart.

# Regional baseline training contract (11 Nov 2026; historical full-Hanoi counts)

The app's training entrypoint now consumes **hanoi_tiles.csv**, with one pooled row per tile over the latest four quarters, rather than the tile-quarter table. Rebuild towers/cells and both feature tables before training; older processed files lack the current infrastructure, activity and context columns. The historical full-Hanoi pooled table had **5,212 rows**. The 12-district rebuild on 18 November has **852 rows**, spanning 2025 Q4–2026 Q3.

The feature CLI skips physics by default: `theory_mbps` is intentionally NaN and the remaining features and schema are unchanged. Use `--step features --include-physics` to calculate the theory feature for hybrid work. The Python table builders and PointFeaturizer accept `include_physics=False` for baseline callers; their default retains the physics-enabled behavior used by existing notebooks. The validator accepts the same flag, without relaxing validation of required non-physics columns.

KNN uses coordinates only. Random Forest requires the ordered `config.FEATURE_COLUMNS` except `theory_mbps`. Optional context columns may contain NaN: its saved imputer fills them with medians learned only from each training fold, or zero for a wholly missing column. Missing required non-context features are errors. `quarter_index`, quality labels, test/device counts and measured upload/latency are not direct model inputs. Test counts weight KNN coordinate aggregation, Random Forest training (`sqrt(tests)`), and regional pooling (raw test counts).

The shared PointFeaturizer uses the same processed tower/cell tables, pooled device activity and reference context grid for training and inference. Baselines exclude the physics column; hybrid and physics-only models require it. Static features and unlabeled activity counts are available across held-out blocks; target speeds never enter those features.

The regional bundle is saved under `artifacts/models/regional/<run>/` with the selected model, ordered input columns, training settings/period, evaluation metrics and SHA-256 input fingerprints. The [training guide](training.md) describes the matching out-of-fold report files and standalone tile-quarter CV reports. Keep processed inputs and artifacts from the same run together, and read quadkeys as strings. Raw downloads (`data/raw/*`) remain excluded from Git, while the canonical runtime/training CSVs (`hanoi_towers.csv`, `hanoi_cells.csv`, `hanoi_tiles.csv`, `hanoi_train.csv`), saved models (`artifacts/models/`), and CV, in-sample and regional reports (`artifacts/reports/cv_*.csv`, `artifacts/reports/final_fit_*.json`, `artifacts/reports/regional/`) are tracked in Git.

The earlier 1.5 km comparison (scored under the former four quality levels) selected KNN with regional MAE **20.80 Mbps**, quality accuracy **73.84%**, and **80.10%** evaluated-click coverage. These replace earlier informal accuracy claims and are spatial out-of-fold model-selection results. Production sparse-area grid sampling is not measured by this evaluation. See [training.md](training.md) for full results and limitations.

# 500 m regional output

The default output/evaluation radius is **500 m** (`config.AREA_RADIUS_M`); this does not change the pooled tile targets, feature radii or 2 km spatial CV groups. Historical full-Hanoi run `20261111-152722` selected Random Forest using spatial OOF predictions: MAE **33.54 Mbps**, exact-quality accuracy **69.54%**, coverage **15.56%** (811 qualifying measured regions). The earlier 1.5 km scores above are historical. Tile-centre spacing is about 569 m or more, so the 500 m evaluation has one observation per tile-centred circle; arbitrary UI circles and their added grid samples have different support. See [training.md](training.md#baseline-comparison-500-m) for interpretation and model loading.
