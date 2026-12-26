"""Bar chart of the rates leg on every UK and EU support event. Usage: python chart.py"""
import pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from pathlib import Path
R = Path(__file__).parent / "results"
t = pd.read_csv(R / "trades.csv", parse_dates=["date"]); t = t[(t.family == "A") & t.rates.notna()].iloc[::-1]
v = t.rates * 100
label = [f"{d:%b %Y}  {w} {'adds' if (s > 0) == (w == 'UK') else 'cuts'} support" for d, w, s in zip(t.date, t["where"], t.sign)]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
f, a = plt.subplots(figsize=(9, 6.6), facecolor="#fcfcfb"); a.set_facecolor("#fcfcfb")
a.barh(range(len(t)), v, height=.62, color="#257de0"); a.axvline(0, color="#898781", lw=1)
for i, x in enumerate(v): a.text(x + (.2 if x >= 0 else -.2), i, f"{x:+.1f}%", va="center", ha="left" if x >= 0 else "right", color="#52514e", fontsize=10)
a.set_yticks(range(len(t)), label, color="#0b0b0b"); a.tick_params(length=0); a.set_xticks([]); a.set_xlim(-5, 14.5)
for s in a.spines.values(): s.set_visible(False)
f.suptitle("One event, September 2022, made most of the gilt trade's profit", x=.02, ha="left", fontsize=14, fontweight="bold", color="#0b0b0b")
f.text(.02, .915, "Net return over 20 trading days, scaled to 10% yearly volatility. Sell gilts and buy bunds when the UK\nadds support or an EU country cuts it; the reverse otherwise.", color="#52514e", fontsize=10, va="center")
f.subplots_adjust(left=.36, right=.98, top=.87, bottom=.02); f.savefig(R / "rates_events.png", dpi=150)
