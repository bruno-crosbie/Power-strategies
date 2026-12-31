"""Event study of political responses to energy price shocks. Prices are private inputs (see README) and are not stored here.
Usage: python study.py DATA_DIR"""
import sys, json, numpy as np, pandas as pd
from pathlib import Path
D, OUT = Path(sys.argv[1]), Path(__file__).parent / "results"
HOLDS, H, N = [5, 10, 20, 40, 60], 20, 5000
COST = dict(supply_cut=.006, gas_intervention=.006, stock_release=.002, net_zero=.003, windfall=.004)
UNSEEN = dict(supply_cut="2023", gas_intervention="2026", stock_release="2026", net_zero="2023", windfall="2026")

def etf(t):
    d = pd.read_csv(D / f"{t}.csv", parse_dates=["date"]).set_index("date"); return d.adj_close.astype(float)
def eu(t):
    d = pd.read_csv(D / f"eu_{t}.csv", index_col=0, parse_dates=True); return d.iloc[:, 0].astype(float)
def eia(f):
    d = pd.read_excel(D / f, sheet_name=1, skiprows=2).dropna(); return pd.Series(d.iloc[:, 1].values, pd.to_datetime(d.iloc[:, 0].values)).astype(float)
def rets(p): return p[p > 0].dropna().sort_index().pct_change().dropna()

def series():
    s = {}
    t = pd.DataFrame(json.load(open(D / "ttf.json"))["series"]); t.index = pd.to_datetime(t.date)
    r = t.close.pct_change(); r[t.is_roll_day.astype(bool)] = 0          # the roll-day jump is not a holding return
    # flagged day may be the last day of the old contract; the check in checks() reports which day carries the jump
    s["gas"] = (r.dropna(), t.close)
    b, bno = eia("RBRTEd.xls"), etf("BNO")
    r = pd.concat([rets(b)[:bno.index[0]], rets(bno)]); s["oil"] = (r[~r.index.duplicated()], b)
    c = pd.concat([rets(etf("TAN")), rets(etf("ICLN"))], axis=1).dropna().mean(axis=1)
    s["clean"] = ((c - rets(etf("SPY"))).dropna(), None)
    def basket(names, idx):
        m = pd.concat([rets(eu(n)) for n in names], axis=1).mean(axis=1)
        return ((m - rets(eu(idx))).dropna(), None)
    s["UK"] = basket(["CNA.L", "SSE.L", "UKW.L", "TRIG.L"], "_FTAS")
    s["EU"] = basket(["RWE.DE", "EOAN.DE", "ORSTED.CO"], "_STOXX50E")
    return s

def leg(rule, region):
    return {"supply_cut": "gas", "gas_intervention": "gas", "stock_release": "oil", "net_zero": "clean"}.get(rule, region)

def ratio(price):
    return price / price.rolling(250, min_periods=150).mean().shift(1)

def trade(r, i, sign, hold, cost):
    """i = index position of the entry close; profit is fixed-size, not rebalanced."""
    w = r.iloc[i + 1:i + 1 + hold]
    vol = r.iloc[max(0, i - 59):i + 1].std() * np.sqrt(252)
    g = sign * ((1 + w).prod() - 1)
    return g - cost, min(2, .10 / vol) * (g - cost), len(w)

def run():
    ev = pd.read_csv(Path(__file__).parent / "events.csv", parse_dates=["date"]); S = series(); rows = []
    rat = {k: ratio(v[1]) for k, v in S.items() if v[1] is not None}
    for rule, g in ev.groupby("rule", sort=False):
        busy = {}
        for e in g.sort_values("date").itertuples():
            k = leg(rule, e.region); r = S[k][0]
            d0 = r.index.searchsorted(e.date); i = d0 + 1                 # d0 = event day (or next trading day)
            row = dict(rule=rule, event=e.event, region=e.region, event_date=e.date, sign=e.sign, leg=k)
            if i + 1 >= len(r): rows.append(row | dict(status="no price yet")); continue
            x = rat[k].asof(r.index[i]) if k in rat else np.nan
            row |= dict(entry=r.index[i], ratio=x, day_move=r.iloc[d0])
            if i <= busy.get(k, -1): rows.append(row | dict(status="trade already open")); continue
            if rule == "gas_intervention" and not x >= 1.5: rows.append(row | dict(status="no price shock")); continue
            busy[k] = i + H
            out = {f"net{h}": trade(r, i, e.sign, h, COST[rule])[0] if i + h < len(r) else np.nan for h in HOLDS}
            net, scaled, n = trade(r, i, e.sign, H, COST[rule])
            rows.append(row | dict(status="traded" if n == H else "open", net=net, scaled=scaled, days=n) | out)
    T = pd.DataFrame(rows); T["period"] = ["unseen" if str(d.year) >= UNSEEN[r] else "development" for d, r in zip(T.event_date, T.rule)]
    return T, S, rat

def placebo(t, S, rat, rng):
    """Mean of random same-state trades; returns share at least as good."""
    draws = []
    for e in t.itertuples():
        r = S[e.leg][0]; idx = np.arange(60, len(r) - H - 1); idx = idx[r.index.year[idx] == e.entry.year]
        if e.leg in rat:
            x = rat[e.leg].reindex(r.index, method="ffill").values[idx]; idx = idx[np.abs(x - e.ratio) <= .25]
        v = np.array([trade(r, i, e.sign, H, COST[e.rule])[0] for i in idx]) if len(idx) else np.array([np.nan])
        draws.append((rng.choice(v, N), v.mean(), len(v)))
    m = np.nanmean([d[0] for d in draws], axis=0)
    return dict(p=float((m >= t.net.mean()).mean()), placebo_mean=float(np.nanmean([d[1] for d in draws])), smallest_pool=min(d[2] for d in draws))

def main():
    T, S, rat = run(); rng = np.random.default_rng(1); T.to_csv(OUT / "trades.csv", index=False, float_format="%.5f"); out = {}
    for rule, g in T.groupby("rule", sort=False):
        t = g[g.net.notna()]; o = {}
        for name, x in [("development", t[t.period == "development"]), ("unseen", t[t.period == "unseen"]), ("all", t)]:
            o[name] = dict(n=len(x), mean=x.net.mean(), hit=(x.net > 0).mean(), scaled=x.scaled.mean(), t=x.net.mean() / x.net.std() * len(x) ** .5 if len(x) > 2 else None, holds={h: x[f"net{h}"].mean() for h in HOLDS})
            if len(x): o[name] |= placebo(x, S, rat, rng)
        o["without_best"] = t.net.sort_values().iloc[:-1].mean()
        o["pass"] = [bool(o["development"]["mean"] > 0 and o["unseen"]["mean"] > 0), bool(o["all"]["p"] < .10), bool(o["without_best"] > 0)]
        out[rule] = o
    json.dump(out, open(OUT / "summary.json", "w"), indent=1, default=float)
    print(T[["rule", "event_date", "event", "ratio", "day_move", "status", "net", "net5", "net60", "period"]].assign(event=T.event.str[:38]).to_string(float_format="%.3f"))
    for k, o in out.items():
        print(f"\n{k}: pass={o['pass']} without best={o['without_best']:.3f}")
        for p in ("development", "unseen", "all"):
            q = o[p]; print(f"  {p:12s} n={q['n']} mean={q['mean']:.3f} hit={q['hit']:.2f} t={q['t']} placebo mean={q.get('placebo_mean', np.nan):.3f} p={q.get('p', np.nan):.3f} pool={q.get('smallest_pool')} holds={ {h: round(v, 3) for h, v in q['holds'].items()} }")
if __name__ == "__main__": main()
