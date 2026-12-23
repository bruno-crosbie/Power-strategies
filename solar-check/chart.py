"""results/forecast_error_2025.png: average afternoon solar error by forecast, and results/scores.json."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import signal_model as sm

d, _ = sm.days()
p, coef = sm.predict(d)
scores = {}
for y in ("2024", "2025"):
    s, g = sm.score(d, p, y)
    scores[y] = {"scores": s.to_dict("index"), "satellite_gain": g}
json.dump(scores, open("results/scores.json", "w"), indent=1, default=float)

names = {"neso_day_before": "NESO, day before", "neso_11am": "NESO, latest at 11:00", "neso_corrected": "NESO, corrected",
         "with_satellite": "NESO, corrected + satellite", "with_meter": "NESO, corrected + true morning output"}
v = [scores["2025"]["scores"][k]["mae_mw"] for k in names]
fig, ax = plt.subplots(figsize=(8, 3.4), dpi=150, facecolor="#fcfcfb")
ax.set_facecolor("#fcfcfb")
ax.barh(range(5), v, height=0.5, color=["#b9b8b2"] * 3 + ["#2a78d6", "#b9b8b2"])
for i, x in enumerate(v):
    ax.text(x + 8, i, f"{x:.0f}", va="center", color="#0b0b0b", fontsize=10)
ax.set_yticks(range(5), names.values(), color="#0b0b0b"); ax.invert_yaxis()
ax.set_xlim(0, 850); ax.set_xticks([]); ax.tick_params(length=0)
for s in ax.spines.values():
    s.set_visible(False)
ax.set_title("Average error of the afternoon solar forecast in 2025, MW (lower is better)", loc="left", fontsize=11, color="#0b0b0b", x=-0.42)
fig.tight_layout(); fig.savefig("results/forecast_error_2025.png")
