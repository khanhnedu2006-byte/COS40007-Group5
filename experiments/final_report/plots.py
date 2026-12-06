"""Figures 3, 6 and 7 of the final report, redrawn for the two quality levels and numeric-only scoring.

Run from this folder: python plots.py ../.. (after run_experiments.py). Images go to results/.
"""
import sys
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = sys.argv[1]
RUN = open(f"{R}/artifacts/reports/regional/LATEST").read().strip()
BLUE, LIGHT, ORANGE, GREY = "#257de0", "#9cc3ef", "#f47230", "#666666"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#999", "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.axisbelow": True})

# Figure 3: phân bố tốc độ với ngưỡng 100 Mbps
t = pd.read_csv(f"{R}/data/processed/hanoi_train.csv", dtype={"quadkey": str})
fig, ax = plt.subplots(figsize=(7.2, 3.2))
ax.hist(t.download_mbps, bins=np.logspace(0, np.log10(1000), 45), color=BLUE, edgecolor="white", linewidth=0.6)
ax.set_xscale("log")
ax.axvline(100, color=GREY, ls="--", lw=1)
ax.text(3, ax.get_ylim()[1] * 0.85, "dashed line: 100 Mbps (Fair | Good)", fontsize=8, color=GREY, bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
ax.set_xlabel("Download speed per tile-quarter (Mbps, log scale)"); ax.set_ylabel("Number of tile-quarters")
fig.tight_layout(); fig.savefig("results/f_hist.png", dpi=200); plt.close()

# Figure 6: MAE và RMSE vùng 500 m của 5 model, kèm baseline median
s = pd.read_csv(f"{R}/artifacts/reports/regional/{RUN}/summary.csv")
med = pd.read_csv("results/median_baseline.csv").iloc[0]
names = {"random_forest": "Random Forest", "xgboost_only": "XGBoost", "knn": "KNN", "hybrid": "Hybrid (3GPP + XGBoost)", "physics_only": "Physics only (3GPP)"}
s = s.sort_values("area_mae_mbps", ascending=False)
s["name"] = s.model.map(names)
fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.4))
for ax, col, base, label in ((axes[0], "area_mae_mbps", med.area_mae_mbps, "500 m area MAE (Mbps)"),
                             (axes[1], "area_rmse_mbps", med.area_rmse_mbps, "500 m area RMSE (Mbps)")):
    ax.barh(s.name, s[col], color=[BLUE if m == "random_forest" else LIGHT for m in s.model], height=0.6)
    for y, v in enumerate(s[col]): ax.text(v + 2, y, f"{v:.2f}", va="center", fontsize=8.5)
    ax.axvline(base, color=ORANGE, ls="--", lw=1.2)
    ax.text(base + 2, 4.45, f"median\nbaseline {base + 1e-6:.2f}", color=ORANGE, fontsize=8, va="center")
    ax.set_xlabel(label + ", lower is better"); ax.set_xlim(0, 185)
axes[1].set_yticklabels([])
fig.tight_layout(); fig.savefig("results/f_models.png", dpi=200); plt.close()

# Figure 7: dự đoán OOF của Random Forest so với thực tế
o = pd.read_csv(f"{R}/artifacts/reports/regional/{RUN}/out_of_fold.csv", dtype={"quadkey": str})
o = o[o.tests >= 3]
fig, ax = plt.subplots(figsize=(4.6, 4.2))
ax.scatter(o.download_mbps, o.random_forest_prediction_mbps, s=8, color=BLUE, alpha=0.55, edgecolor="none")
ax.plot([0, 420], [0, 420], color=GREY, ls="--", lw=1)
ax.axvline(100, color="#cfcfcf", lw=0.8); ax.axhline(100, color="#cfcfcf", lw=0.8)
ax.set_xlim(0, 420); ax.set_ylim(0, 420)
ax.set_xlabel("Measured download (Mbps)"); ax.set_ylabel("Random Forest out-of-fold prediction (Mbps)")
fig.tight_layout(); fig.savefig("results/f_pred.png", dpi=200); plt.close()
print(len(o), round(np.corrcoef(o.download_mbps, o.random_forest_prediction_mbps)[0, 1], 3), RUN)
