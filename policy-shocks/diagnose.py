"""Checks run after the main result. None of these can turn a failed rule into a pass.
Usage: python diagnose.py DATA_DIR"""
import json, warnings, numpy as np, pandas as pd, study as s
warnings.filterwarnings("ignore")
T, S, rat = s.run(); T = T[T.net.notna()]; out = {}
rng = np.random.default_rng(2)

def horizon_p(t, h, n=5000):
    t = t[t[f"net{h}"].notna()]; draws = []
    for e in t.itertuples():
        r = S[e.leg][0]; idx = np.arange(60, len(r) - h - 1); idx = idx[r.index.year[idx] == e.entry.year]
        if e.leg in rat: idx = idx[np.abs(rat[e.leg].reindex(r.index, method="ffill").values[idx] - e.ratio) <= .25]
        c = (1 + r).cumprod().values; v = e.sign * (c[idx + h] / c[idx] - 1) - s.COST[e.rule]; draws.append(rng.choice(v, n))
    a = t[f"net{h}"].mean(); return dict(n=len(t), mean=a, p=float((np.mean(draws, axis=0) >= a).mean()))
out["horizons"] = {k: {h: horizon_p(g, h) for h in s.HOLDS} for k, g in T.groupby("rule", sort=False)}

def rerun(events, r, rule, h=20, lag=1):
    v = []
    for e in events.itertuples():
        i = r.index.searchsorted(e.event_date) + lag
        if i + h < len(r): v.append(e.sign * ((1 + r.iloc[i + 1:i + 1 + h]).prod() - 1) - s.COST[rule])
    return dict(n=len(v), mean=float(np.mean(v)), hit=float(np.mean(np.array(v) > 0)))
nz = T[T.rule == "net_zero"]; spy = s.rets(s.etf("SPY")); un = nz[nz.period == "unseen"]; d = {}
for f in ["TAN", "ICLN", "FAN", "PBW", "QCLN"]: d[f] = {p: rerun(g, (s.rets(s.etf(f)) - spy).dropna(), "net_zero") for p, g in nz.groupby("period")}
c = pd.concat([s.rets(s.etf("TAN")), s.rets(s.etf("ICLN"))], axis=1).dropna().mean(axis=1); m = pd.concat([c, spy], axis=1, keys=["c", "m"]).dropna()
beta = (m.c.rolling(250).cov(m.m) / m.m.rolling(250).var()).shift(1); h = (m.c - beta * m.m).dropna()
d["beta hedged"] = {p: rerun(g, h, "net_zero") for p, g in nz.groupby("period")}
base = S["clean"][0]
for hh in (10, 15, 20, 25, 30): d[f"hold {hh}"] = {p: rerun(g, base, "net_zero", hh) for p, g in nz.groupby("period")}
for lag in (2, 3, 5): d[f"enter day {lag}"] = {p: rerun(g, base, "net_zero", 20, lag) for p, g in nz.groupby("period")}
ev = pd.read_csv("events.csv", parse_dates=["date"]).rename(columns={"date": "event_date"}); ev = ev[(ev.rule == "net_zero")].merge(nz[["event_date", "period"]], on="event_date")
for name, g in [("granted", ev[ev.sign > 0]), ("removed", ev[ev.sign < 0]), ("US events", ev[ev.region == "US"]), ("EU and UK events", ev[ev.region != "US"]), ("dates checked", ev[ev.checked == "yes"])]:
    d[name] = {p: rerun(x, base, "net_zero") for p, x in g.groupby("period")}
out["net_zero"] = d

nbp = s.rets(s.eu("nbpf_full")); fl = pd.DataFrame(json.load(open(s.D / "ttf.json"))["series"]); fl = pd.to_datetime(fl.date[fl.is_roll_day])
nbp[nbp.index.isin([nbp.index[nbp.index.searchsorted(x) - 1] for x in fl])] = 0   # NBP contract rolls one trading day before TTF
nbp = nbp[nbp.index >= "2021-01-04"]
out["nbp"] = {k: {p: rerun(g, nbp, k) for p, g in T[T.rule == k].groupby("period")} for k in ("gas_intervention", "supply_cut")}

# Size of move: is volatility higher after events than on same-state random days?
def absmove(k):
    g = T[T.rule == k]; a = np.mean([abs(x + s.COST[k]) for x in g.net]); draws = []
    for e in g.itertuples():
        r = S[e.leg][0]; idx = np.arange(60, len(r) - 21); idx = idx[r.index.year[idx] == e.entry.year]
        if e.leg in rat: idx = idx[np.abs(rat[e.leg].reindex(r.index, method="ffill").values[idx] - e.ratio) <= .25]
        c = (1 + r).cumprod().values; draws.append(rng.choice(np.abs(c[idx + 20] / c[idx] - 1), 5000))
    return dict(actual=a, random=float(np.mean(draws)), p=float((np.mean(draws, axis=0) >= a).mean()))
out["absolute_move"] = {k: absmove(k) for k in T.rule.unique()}
out["event_day_move"] = {k: float((g.day_move * g.sign).mean()) for k, g in T.groupby("rule")}

# Reaction function
E = pd.read_csv("events.csv", parse_dates=["date"]); rf = {}
for rule, k, start in (("gas_intervention", "gas", "2021-08-01"), ("stock_release", "oil", "1990-01-01")):
    x = rat[k].dropna()[start:]; dates = E.date[E.rule == rule].values
    hit = np.array([((dates > t) & (dates <= t + np.timedelta64(28, "D"))).any() for t in x.index.values]); b = pd.cut(x, [0, .8, 1, 1.2, 1.5, 2, 9])
    rf[rule] = [dict(ratio=str(i), days=int(n), share=float(v)) for i, v, n in zip(*(lambda q: (q.index, q["mean"], q["count"]))(pd.Series(hit, x.index).groupby(b, observed=False).agg(["mean", "count"])))]
out["reaction_function"] = rf
json.dump(out, open("results/checks.json", "w"), indent=1, default=float); print(json.dumps(out, indent=None, default=lambda v: round(float(v), 3)))

# Event found after scoring: UK pauses the 2027 subsidy auction (reported 3 November 2026). Not in the scored sample.
late = pd.DataFrame([dict(event_date=pd.Timestamp("2026-11-03"), sign=-1)])
out["found_after_scoring"] = {"UK pauses 2027 auction": rerun(late, base, "net_zero")}
json.dump(out, open("results/checks.json", "w"), indent=1, default=float)
