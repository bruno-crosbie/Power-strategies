"""Upper bound on prices: does the morning solar surprise say anything about afternoon prices that morning prices don't?

Uses the satellite surprise and also the true morning output (perfect knowledge). 2024 and 2025 only.
"""
import json

import numpy as np
import pandas as pd

import signal_model as sm

COST = 1.0      # GBP/MWh round trip, as in the imbalance strategy


def hac(x, y, lags=5):
    x = np.column_stack([np.ones(len(x)), x]); b = np.linalg.lstsq(x, y, rcond=None)[0]; u = x * (y - x @ b)[:, None]
    s = u.T @ u
    for l in range(1, lags + 1):
        g = u[l:].T @ u[:-l]; s += (1 - l / (lags + 1)) * (g + g.T)
    i = np.linalg.inv(x.T @ x)
    return b, b / np.sqrt(np.diag(i @ s @ i))


d, _ = sm.days()
p = pd.read_pickle(sm.DATA / "prices.pkl")
loc = sm._local(p.index); p["day"] = sm._day(p.index); p["gap"] = p.mid - p.da; p["imb"] = p.sip - p.mid
am = p[(loc.hour >= 7) & (loc.hour + loc.minute / 60 < 10.5)].groupby("day").gap.mean().rename("am_gap")
pm = p[(loc.hour >= 12) & (loc.hour < 16)].groupby("day")[["gap", "imb"]].mean()
d = d.join(am).join(pm).dropna().loc["2024":"2025"]
rows = []
for target, text in (("gap", "afternoon within-day minus day-ahead"), ("imb", "afternoon imbalance minus within-day")):
    for sig in ("surprise", "meter"):
        for yr in ("2024", "2025", "both"):
            q = d if yr == "both" else d.loc[yr]
            b, t = hac(np.column_stack([q[sig] / 1e3, q["update"] / 1e3, q.am_gap]), q[target].values)
            rows.append({"target": text, "signal": sig, "year": yr, "days": len(q), "gbp_per_gw": round(b[1], 2), "t": round(t[1], 2)})
print(pd.DataFrame(rows).to_string())
# simple trade on the imbalance gap: 2024 sets the direction and the size threshold, 2025 is scored once
trades = {}
for sig in ("surprise", "meter"):
    tr, va = d.loc["2024"], d.loc["2025"]
    side = np.sign(np.polyfit(tr[sig], tr.imb, 1)[0]); cut = tr[sig].abs().quantile(0.7)
    pnl = (side * np.sign(va[sig]) * va.imb - COST)[va[sig].abs() > cut]
    trades[sig] = {"trades": len(pnl), "gbp_per_mwh": round(pnl.mean(), 2), "t": round(pnl.mean() / pnl.std() * len(pnl) ** 0.5, 2), "hit": round((pnl > 0).mean(), 2)}
print(trades)
json.dump({"regressions": rows, "trades_2025": trades}, open(sm.DATA.parent / "results" / "price_check.json", "w"), indent=1, default=float)
