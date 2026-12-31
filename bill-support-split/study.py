"""Event study: UK bill support against EU refusal. Prices are private inputs and are not stored here.
Usage: python study.py DATA_DIR"""
import sys, json, numpy as np, pandas as pd
from pathlib import Path
D, HERE = Path(sys.argv[1]), Path(__file__).parent
HOLDS, H, N = [5, 10, 20, 40, 60], 20, 5000
COST = dict(rates=.0004, shares=.0015, sterling=.0003, gas=.012, suppliers=.004)
MAIN = ["rates", "shares"]
CRISIS = ("2022-09-01", "2022-10-31")

def px(f, col=0): return pd.read_csv(D / f, index_col=0, parse_dates=True).iloc[:, col].astype(float).dropna()
def bond(f):
    d = pd.read_csv(D / f, parse_dates=["datetime"])                     # bars open 21:00-22:00 UTC, so they belong to the next day
    d.index = (d.datetime.dt.tz_convert(None) + pd.Timedelta("3h")).dt.normalize(); s = d.close.astype(float)
    return s[s.index.dayofweek < 5]
def etf(f): return pd.read_csv(D / f, index_col="date", parse_dates=True).adj_close.astype(float)
def diff(a, b):
    p = pd.concat([a, b], axis=1, sort=True).dropna(); r = p.pct_change().dropna(); return r.iloc[:, 0] - r.iloc[:, 1]

def series():
    s = dict(rates=-diff(bond("UK10YB_D.csv"), bond("DE10YB_D.csv")), shares=diff(px("FTMC.csv"), px("STOXX50E.csv")),
             sterling=-diff(etf("FXB.csv"), etf("FXE.csv")), suppliers=diff(px("CNA.L.csv"), px("EOAN.DE.csv")))
    ttf = px("ttf_eur.csv"); ttf = ttf * px("DEXUSEU.csv").reindex(ttf.index, method="ffill")
    g = diff(px("nbp_usd.csv"), ttf); m = g.index.to_period("M")
    back = pd.Series(1, g.index).groupby(m).cumcount(ascending=False); fwd = pd.Series(1, g.index).groupby(m).cumcount()
    g[(back.values <= 2) | (fwd.values == 0)] = 0; s["gas"] = g
    return {k: v["2016":] for k, v in s.items()}

def trade(r, i, sign, hold, cost):
    vol = r.iloc[max(0, i - 59):i + 1].std() * np.sqrt(252); w = r.iloc[i + 1:i + 1 + hold]
    if len(w) < hold: return np.nan
    return min(5, .10 / vol) * (sign * w.sum() - cost)

def run(S):
    ev = pd.read_csv(HERE / "events.csv", parse_dates=["date"]); rows = []
    for fam, g in ev.groupby("family"):
        busy = None
        for e in g.sort_values("date").itertuples():
            row = dict(family=fam, date=e.date, where=e.where, sign=e.sign, event=e.event)
            r = S["rates"]; i = r.index.searchsorted(e.date) + 1
            if busy is not None and i <= busy: rows.append(row | dict(status="trade already open")); continue
            busy = i + H
            for leg, r in S.items():
                j = r.index.searchsorted(e.date)
                if j < 60: continue
                if j + 1 >= len(r): row[leg] = np.nan; continue
                row[f"{leg}_day0"] = e.sign * r.iloc[j]
                for h in HOLDS: row[f"{leg}_{h}"] = trade(r, j + 1, e.sign, h, COST[leg])
                row[leg] = row[f"{leg}_{H}"]
            for h in HOLDS: row[f"main_{h}"] = np.mean([row.get(f"{l}_{h}", np.nan) for l in MAIN])
            row["main"] = row[f"main_{H}"]; row["status"] = "traded" if row["main"] == row["main"] else "not finished"
            rows.append(row)
    return pd.DataFrame(rows)

def pools(S):
    """Every possible +1 and -1 trade by leg and year, on a shared calendar so the main trade keeps its two legs on the same dates."""
    cal = S["rates"].index.intersection(S["shares"].index); P = {}
    for leg, r in S.items():
        idx = cal if leg in MAIN else r.index
        for sg in (1, -1): P[leg, sg] = pd.Series([trade(r, r.index.get_loc(d), sg, H, COST[leg]) if r.index.get_loc(d) >= 60 else np.nan for d in idx], idx)
    for sg in (1, -1): P["main", sg] = (P["rates", sg] + P["shares", sg]) / 2
    return P

def placebo(t, leg, P, rng):
    m = np.zeros(N)
    for e in t.itertuples():
        v = P[leg, e.sign]; m += rng.choice(v[v.index.year == e.date.year].dropna().values, N)
    return float((m / len(t) >= t[leg].mean()).mean())

def main():
    S = series(); T = run(S); P = pools(S); rng = np.random.default_rng(1); out = {}
    T.to_csv(HERE / "results/trades.csv", index=False, float_format="%.5f")
    for leg in ["main"] + list(S):
        t = T[T[leg].notna()]; scored = t if leg in ["main"] + MAIN else t[t.family == "A"]
        crisis = scored.date.between(*CRISIS)
        parts = dict(all=scored, development=scored[scored.date < "2024"], unseen=scored[scored.date >= "2024"], without_best=scored.drop(scored[leg].idxmax()),
                     without_crisis=scored[~crisis], A=t[t.family == "A"], B=t[t.family == "B"], uk_only=t[(t.family == "A") & (t["where"] == "UK")])
        o = {k: dict(n=len(x), mean=x[leg].mean(), hit=(x[leg] > 0).mean(), p=placebo(x, leg, P, rng)) for k, x in parts.items()}
        o["t"] = scored[leg].mean() / scored[leg].std() * len(scored) ** .5
        o["holds"] = {h: scored[f"{leg}_{h}"].mean() for h in HOLDS}
        if leg != "main": o["day0"] = scored[f"{leg}_day0"].mean()
        o["pass"] = [bool(x) for x in (o["development"]["mean"] > 0 and o["unseen"]["mean"] > 0, o["all"]["p"] < .10, o["without_best"]["mean"] > 0, o["without_crisis"]["mean"] > 0)]
        if leg in ["main"] + MAIN: o["pass"].append(bool(o["A"]["mean"] > 0 and o["B"]["mean"] > 0))
        out[leg] = o
    json.dump(out, open(HERE / "results/summary.json", "w"), indent=1)
    for k, o in out.items():
        print(f"\n{k}: t={o['t']:.2f} pass={o['pass']} day0={o.get('day0')} holds={ {h: round(v*100,2) for h, v in o['holds'].items()} }")
        for n, x in o.items():
            if isinstance(x, dict) and "hit" in x: print(f"  {n:15s} n={x['n']:3d} mean={x['mean']*100:6.2f}% hit={x['hit']:.2f} p={x['p']:.3f}")
if __name__ == "__main__": main()
