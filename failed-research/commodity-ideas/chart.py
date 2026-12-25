"""Growth of each idea on unseen data, after costs."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
d = 100 * pd.read_csv("results/unseen_daily.csv", index_col=0, parse_dates=True).cumsum()
c = 100 * pd.read_csv("results/unseen_carbon_trades.csv", index_col=0, parse_dates=True).net.cumsum()
fig, ax = plt.subplots(figsize=(10, 5.4), dpi=130)
for k, n, col, o in [("corn", "Petrol pulls corn", "#1a7f4b", 0), ("sugar", "Brazil sugar or fuel", "#8a8f98", 3), ("diesel", "Atlantic diesel", "#8a8f98", -1), ("cattle", "Feedlot storms", "#8a8f98", -1)]:
    ax.plot(d.index, d[k], color=col, lw=2.2 if k == "corn" else 1.2)
    ax.annotate(n, (d.index[-1], d[k].iloc[-1] + o), xytext=(6, 0), textcoords="offset points", va="center", color=col if k == "corn" else "#555")
ax.step(c.index, c, where="post", color="#4a6fa5", lw=1.4)
ax.annotate("California carbon\n(unscaled, 32 auctions)", (c.index[-1], c.iloc[-1]), xytext=(6, 0), textcoords="offset points", va="center", color="#4a6fa5")
ax.axhline(0, color="#333", lw=.8)
ax.set_title("Only the petrol and corn rule made money on unseen data", loc="left", fontsize=13)
ax.set_ylabel("Total profit after costs, % of capital")
ax.spines[["top", "right"]].set_visible(False)
ax.set_xlim(d.index[0], pd.Timestamp("2029-03-01"))
fig.tight_layout()
fig.savefig("results/unseen.png")
