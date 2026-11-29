## Retraining pipeline - quarter 2026-3

| Item | Value |
| --- | --- |
| New quarter | 2026-3 |
| Data quality | PASS |
| Drifted features | 0% |
| Target PSI | 0.109 |
| Production MAE on new quarter | 55.4 Mbps |
| Candidate CV MAE | 50.6 Mbps |
| Promote | YES |
| Retraining reasons | new quarter 2026-3 not used by production model |
| Comparison | held-out 2026-3 tiles (696 rows): with new data 57.75 vs without 58.92 Mbps MAE (limit 60.09) |

Gates: retrain_needed = pass, beats_baselines = pass, new_data_does_not_hurt = pass
