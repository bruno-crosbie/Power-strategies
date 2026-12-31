"""Cumulative unseen profit of the crack rules. Writes results/unseen.png."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

d = pd.read_csv("results/crack_unseen_daily.csv", index_col=0, parse_dates=True).cumsum() * 100
fig, ax = plt.subplots(figsize=(9, 5), dpi=130, facecolor="#fcfcfb")
ax.set_facecolor("#fcfcfb")
for r in "BCDEF":
    ax.plot(d.index, d[r], color="#c3c2b7", lw=1.2)
ax.plot(d.index, d["I"], color="#eb6834", lw=2)
ax.plot(d.index, d["A"], color="#2a78d6", lw=2)
ax.text(d.index[-1] + pd.Timedelta(days=50), d["I"].iloc[-1], "Always long (I)", va="center", color="#0b0b0b")
ax.text(d.index[-1] + pd.Timedelta(days=50), d["A"].iloc[-1], "Buy when low (A)", va="center", color="#0b0b0b")
ax.text(d.index[-1] + pd.Timedelta(days=50), -16, "Rules B to F", va="center", color="#52514e")
ax.axhline(0, color="#898781", lw=.8)
ax.grid(axis="y", color="#e1e0d9", lw=.7)
ax.spines[["top", "right", "left"]].set_visible(False)
ax.tick_params(length=0, colors="#52514e")
ax.set_xlim(d.index[0], d.index[-1] + pd.Timedelta(days=900))
ax.set_xticks(pd.to_datetime([f"{y}-01-01" for y in range(2014, 2025, 2)]), range(2014, 2025, 2))
ax.set_ylabel("Total profit after costs, % of capital", color="#52514e")
ax.set_title("Crack spread rules on unseen data, January 2013 to April 2024", loc="left", color="#0b0b0b", fontsize=12)
fig.tight_layout()
fig.savefig("results/unseen.png")
