## Retraining pipeline - quarter 2026-3

| Item | Value |
| --- | --- |
| New quarter | 2026-3 |
| Data quality | PASS |
| Drifted features | 0% |
| Target PSI | 0.109 |
| Production MAE on new quarter | 154.5 Mbps (in-sample) |
| Candidate CV MAE | 51.0 Mbps |
| Promote | YES |
| Retraining reasons | live MAE 154.5 is 3.05x the CV MAE |
| Comparison | held-out 2026-3 tiles (696 rows): with new data 53.72 vs without 54.23 Mbps MAE (limit 55.31) |

Gates: retrain_needed = pass, beats_baselines = pass, new_data_does_not_hurt = pass
