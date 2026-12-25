"""Leak and robustness checks on the chosen solar version. These explain the 2026 result; none is used to pick a version."""
import json

import numpy as np
import pandas as pd

import features
import harness
import solar_input as S
from config import DATA, DECISION_LEAD, RESULTS


def run(df, extra, period):
    return harness.walk_forward(S.make(extra), df, period)


def gain(b, a):
    g = b.groupby(b.start.dt.date).pnl.sum() - a.groupby(a.start.dt.date).pnl.sum()
    return round(float(g.sum())), round(float(g.mean() / g.std() * len(g) ** 0.5), 2)


df = S.table()
full = S.EXTRA[S.CHOSEN]
f = pd.read_parquet(DATA / "solar_forecasts.parquet")[["target", "publish", "value"]]
T = df.start - DECISION_LEAD
late = df.copy()                                                       # forecasts reach us an hour later, output another hour later
fc = features._asof(f, df.start, T - pd.Timedelta(minutes=60))
late["solar_rev"] = df.solar_rev - df.solar_fc + fc; late["solar_fc"] = fc
late["solar_err_mean_2h"] = df.solar_err_mean_2h.shift(2)
old = df.copy(); old["solar_fc"] = df.solar_fc.shift(48)                 # yesterday's forecast: season and time of day only
cases = {"chosen version": (df, full), "all solar data arrives 1 hour later": (late, full),
         "forecast and revision only (no output estimate)": (df, ["solar_rev", "solar_fc"]),
         "yesterday's solar forecast instead": (old, ["solar_fc"])}
out = {}
for period in ("valid", "test"):
    a = run(df, [], period)
    for name, (d, x) in cases.items():
        b = run(d, x, period); m = harness.metrics(b); g = gain(b, a)
        out[f"{period}: {name}"] = {"pnl_gbp": m["pnl_gbp"], "after_extra_slippage_gbp": m["pnl_stress_gbp"], "gain_gbp": g[0], "t": g[1]}
        print(period, name, out[f"{period}: {name}"])
b = run(df, full, "test")
for c in (1, 2, 3, 4, 5):
    print("cost", c, round(float((b.pnl_gross - b.pos.abs() * 0.5 * c).sum())), end=" | ")
r = b[b.pos != 0]
print("\nby side", r.groupby(np.sign(r.pos)).pnl.agg(["sum", "size"]).round().to_dict())
d = r.groupby(r.start.dt.date).pnl.sum().sort_values(ascending=False); print("best 5 days", round(d.head(5).sum()), "of", round(d.sum()))
q = b[b.solar_fc > 200].copy(); q["bucket"] = pd.qcut(q.solar_fc, 5, labels=False)
print(q.groupby("bucket").agg(solar=("solar_fc", "mean"), gap=("spread", "mean"), short=("niv", lambda x: (x > 0).mean())).round(2))
ov = df[(df.solar_fc > 200)]; print(ov.groupby([ov.start.dt.year, pd.cut(ov.solar_fc, [200, 3000, 7000, 20000])], observed=True).spread.mean().unstack().round(2))
(RESULTS / "solar_input_checks.json").write_text(json.dumps(out, indent=1))
