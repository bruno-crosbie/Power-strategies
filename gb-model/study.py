"""Walk-forward backtest of the supply stack against the marks in RULES.md.

  python study.py fit  2024            refit each quarter of 2024 on the 24 months before it, save parameters and hourly output
  python study.py fit  2025 2026
  python study.py score 2024           choices are made here
  python study.py score 2025 2026      test, with the choices read from results/choices.json
"""
from __future__ import annotations

import os
os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import json
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import build
import model

RES = build.ROOT / "results"
RUN = build.OUT / "runs"
DAY = pd.Timedelta(days=1)
END = pd.Timestamp("2026-12-25", tz="UTC")
SET = {"days": 100, "qty": .05, "prior": .1}
UK = build.UK


def t_stat(d, lags=7):
    """Newey-West t value of the mean."""
    d = pd.Series(d).dropna()
    v = d.var() + 2 * sum((1 - k / (lags + 1)) * d.cov(d.shift(k)) for k in range(1, lags + 1))
    return round(float(d.mean() / np.sqrt(v / len(d))), 2) if v > 0 else 0.


# ---------------------------------------------------------------- refits
def quarter(a):
    warnings.filterwarnings("ignore")
    a = pd.Timestamp(a, tz="UTC")
    b = min(a + pd.DateOffset(months=3), END)
    u = build.units(a.tz_localize(None))
    h = build.half_hourly(u)
    tr = h[(h.index >= a - pd.DateOffset(months=24)) & (h.index < a - DAY)]
    q = model.fit(tr, "mid", **SET)
    te = h[(h.index >= a) & (h.index < b)]
    out = {"explain": model.clear(te, q)}
    for k, issue in (("forecast", "auction"), ("near", "2h")):
        f = build.with_units(pd.read_parquet(RUN / f"inputs_{issue}.parquet"), u)
        # the first months are used only to train the statistical models that read the stack's output
        out[k] = model.clear(f[(f.index >= a) & (f.index < b)], q)
        if a == pd.Timestamp("2024-01-01", tz="UTC"):
            out[k + "_before"] = model.clear(f[f.index < a], q)
    # plain gas plant cost: one efficiency and one markup, least absolute error on the same rows
    x = tr[["F", "mid"]].dropna()
    from scipy.optimize import minimize
    r = minimize(lambda z: (x.mid - x.F * z[0] - z[1]).abs().mean(), [2., 5.], method="Nelder-Mead").x
    out["explain"]["plain"] = te.F.reindex(out["explain"].index) * r[0] + r[1]
    return a, q, u, out


def fit(years):
    RUN.mkdir(parents=True, exist_ok=True)
    RES.mkdir(exist_ok=True)
    warnings.filterwarnings("ignore")
    u = build.units("2024-01-01")
    for issue in ("auction", "2h"):
        build.forecast(u, issue).to_parquet(RUN / f"inputs_{issue}.parquet")
    starts = [str(d.date()) for y in years for d in pd.date_range(f"{y}-01-01", periods=4, freq="QS") if d.tz_localize("UTC") < END]
    f = RES / "parameters.csv"
    old = pd.read_csv(f, index_col=0) if f.exists() else pd.DataFrame()
    with ProcessPoolExecutor(4) as ex:
        for a, q, u, out in ex.map(quarter, starts):
            for k, o in out.items():
                o.to_parquet(RUN / f"{k}_{a:%Y%m%d}.parquet")
            old = pd.concat([old.drop(index=f"{a:%F}", errors="ignore"), pd.DataFrame([dict(zip(model.NAMES, q.round(4)))], [f"{a:%F}"])]).sort_index()
            old.to_csv(f)
            u.to_parquet(RUN / f"units_{a:%Y%m%d}.parquet")
            print(f"{a:%F} fitted", flush=True)


def clear_again():
    """Rebuild the forecast inputs and clear them with the saved parameters and unit costs, without refitting."""
    q = pd.read_csv(RES / "parameters.csv", index_col=0)
    for issue, k in (("auction", "forecast"), ("2h", "near")):
        f0 = build.forecast(build.units("2024-01-01"), issue)
        f0.to_parquet(RUN / f"inputs_{issue}.parquet")
        for s, p in q.iterrows():
            a = pd.Timestamp(s, tz="UTC")
            f = build.with_units(f0, pd.read_parquet(RUN / f"units_{a:%Y%m%d}.parquet"))
            model.clear(f[(f.index >= a) & (f.index < min(a + pd.DateOffset(months=3), END))], p.values).to_parquet(RUN / f"{k}_{a:%Y%m%d}.parquet")
            if s == "2024-01-01":
                model.clear(f[f.index < a], p.values).to_parquet(RUN / f"{k}_before_{a:%Y%m%d}.parquet")


def runs(k):
    return pd.concat([pd.read_parquet(p) for p in sorted(RUN.glob(f"{k}_*.parquet")) if "before" not in p.name or "before" in k]).sort_index()


# ---------------------------------------------------------------- scores
def err(p, a, day=None):
    e = (p - a).dropna()
    a = a.reindex(e.index)
    return {"mae": round(e.abs().mean(), 2), "bias": round(e.mean(), 2), "r2": round(1 - (e ** 2).sum() / ((a - a.mean()) ** 2).sum(), 3),
            "corr": round(p.reindex(e.index).corr(a), 3), "n": len(e)}


def within(x, years):
    return x[x.index.tz_convert(UK).year.isin(years)]


def score_explain(years):
    o, h = runs("explain"), build.outturn()
    x = within(o.rename(columns={"imports": "cables"}).join(h.drop(columns=["wind"])), years).dropna(subset=["mid"])
    r = {"stack": err(x.price, x.mid), "plain": err(x.plain, x.mid), "stack_vs_auction": err(x.price, x.da),
         "auction_vs_index": err(x.da, x.mid), "by_year": {int(y): err(g.price, g.mid) for y, g in x.groupby(x.index.year)}}
    r["below_plain"] = round(1 - r["stack"]["mae"] / r["plain"]["mae"], 3)
    r["volumes"] = {}
    for k, c, v in (("gas", "gas", x.ccgt + x.ocgt), ("imports", "cables", x.imports), ("biomass", "biomass", x.biomass_out)):
        v = v / 1e3
        r["volumes"][k] = {"model": round(x[c].mean(), 2), "actual": round(v.mean(), 2), "corr": round(x[c].corr(v), 3), "mae": round((x[c] - v).abs().mean(), 2)}
    return r


def table():
    """Hourly forecast rows with everything known at 09:00 on D-1."""
    x = pd.read_parquet(RUN / "inputs_auction.parquet")
    o = pd.concat([runs("forecast"), pd.read_parquet(RUN / "forecast_before_20240101.parquet")]).sort_index()
    o = o[~o.index.duplicated()]
    x["st"], x["spare"], x["slope"], x["st_imp"], x["st_gas"] = o.price, o.spare, o.slope, o.imports, o.gas
    x["hr"], x["dow"] = x.index.tz_convert(UK).hour, x.day.dt.dayofweek
    x["resid"] = x.demand - x.wind
    x = x[x.resid.notna()]
    first = ~x.duplicated(["day", "hr"])
    key = pd.MultiIndex.from_frame(x[["day", "hr"]])
    piv = x[first].pivot(index="day", columns="hr", values="da")
    for k in (1, 2, 7):
        s = piv.copy()
        s.index = s.index + k * DAY
        x[f"da{k}"] = s.stack().reindex(key).values
    m = piv.mean(axis=1)
    x["m1"], x["m7"] = m.shift(1, freq="D").reindex(x.day).values, m.rolling(7, min_periods=4).mean().shift(1, freq="D").reindex(x.day).values
    g = x.groupby("day").resid
    x["r_max"], x["r_min"], x["r_mean"] = g.transform("max"), g.transform("min"), g.transform("mean")
    x["r7"] = x.groupby("day").resid.mean().rolling(7, min_periods=4).mean().shift(1, freq="D").reindex(x.day).values
    # level correction: the stack's mean error over the last week of auctions
    e = (x.da - x.st).groupby(x.day).mean()
    x["level"] = e.rolling(7, min_periods=3).mean().shift(1, freq="D").reindex(x.day).values
    return x


LIN = ["F", "resid", "nuclear", "hydro", "FR", "BE", "NL", "NO", "DK", "IE", "gascap", "cable"]
BASE = ["hr", "dow", "wind", "demand", "solar", "resid", "r_max", "r_min", "r_mean", "r7", "miss", "nuclear", "F", "gas", "gascap", "cable", "bat", "FR", "BE", "NL", "NO", "DK", "IE",
        "da1", "da2", "da7", "m1", "m7"]
STACK = ["st", "stackL", "level", "spare", "slope", "st_imp", "st_gas"]


def predictors(x, w):
    """Linear and tree forecasts, refitted monthly on the last two years. w: weight of the level correction."""
    from lightgbm import LGBMRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    x = x.copy()
    for a, b in (("FR", "FR"), ("BE", "BE"), ("NL", "NL"), ("NO", "NO_1"), ("DK", "DK_1"), ("IE", "IE_SEM")):
        x[a] = x[f"p_{b}"]
    x["gascap"], x["cable"] = x[[f"g{j}" for j in range(len(build.EFF))]].sum(axis=1), x[list(build.CABLES)].sum(axis=1)
    x["stackL"] = x.st + w * x.level.fillna(0)
    L = x[LIN].copy()
    L["Fr"], L["r2"] = x.F * x.resid / 1e4, (x.resid / 1e4) ** 2
    for h in range(24):
        L[f"h{h}"] = (x.hr == h) * 1.
    LL = pd.concat([L, x[["da1", "da2", "da7", "m1", "m7"]]], axis=1)
    y = x.da - x.m7
    ok = x[["st", "m7", "da1", "da2", "da7", "level"]].notna().all(axis=1) & L.notna().all(axis=1)
    out = pd.DataFrame(np.nan, x.index, ["linear", "linear_lags", "trees", "trees_stack"])
    for m in pd.date_range(pd.Timestamp("2024-01-01"), x.day.max(), freq="MS"):
        te = ok & (x.day >= m) & (x.day < m + pd.offsets.MonthBegin(1))
        tr = ok & x.da.notna() & (x.day < m) & (x.day >= m - pd.DateOffset(years=2))
        if not te.any():
            continue
        for n, X in (("linear", L), ("linear_lags", LL)):
            r = make_pipeline(StandardScaler(), Ridge(3.)).fit(X[tr], x.da[tr])
            out.loc[te, n] = r.predict(X[te])
        for n, c in (("trees", BASE), ("trees_stack", BASE + STACK)):
            p = 0
            for seed in range(3):
                f = LGBMRegressor(n_estimators=300, learning_rate=.04, num_leaves=15, min_child_samples=40, subsample=.8, subsample_freq=1, colsample_bytree=.6,
                                  verbose=-1, n_jobs=4, random_state=seed, objective="huber", alpha=60.).fit(x.loc[tr, c], y[tr])
                p = p + f.predict(x.loc[te, c]) / 3
            out.loc[te, n] = p + x.m7[te]
    out["stack"], out["stackL"], out["naive"] = x.st, x.stackL, x.da1
    return x, out[ok]


def trade(p, x, thr, cost=1., more=True):
    """Limit orders in the auction at forecast -/+ thr, 1 MW, closed at the market index of the hour."""
    gap = p - x.da
    pos = np.sign(gap).where(gap.abs() > thr, 0.)
    v = (pos * (x["mid"] - x.da) - pos.abs() * cost).where(x["mid"].notna() & x.da.notna() & p.notna())
    d = v.groupby(x.day).sum()
    return {"mwh": int(pos.abs().sum()), "gbp": round(float(v.sum())), "per_mwh": round(float(v.sum() / max(pos.abs().sum(), 1)), 2), "t": t_stat(d),
            "without_best5": round(float(d.sum() - d.nlargest(5).sum())), "by_year": {int(k): round(float(g)) for k, g in v.groupby(x.day.dt.year).sum().items()},
            **({"cost_2": trade(p, x, thr, 2., False), "cost_3": trade(p, x, thr, 3., False),
                "buy": round(float(v[pos > 0].sum())), "sell": round(float(v[pos < 0].sum()))} if more else {})}


# ---------------------------------------------------------------- imbalance direction 90 minutes ahead (method of weather-engine/integrate.py)
IMB = ["niv_last", "niv_mean", "spread_mean", "wind_err", "demand_err", "s1", "c1"]
IMBX = ["gap", "spare", "slope", "niv_slope"]


def imbalance_table():
    o = build.outturn()
    o = o[o.index >= "2022-01-01"]
    w = build.history("2h")
    w.index = w.index.astype("datetime64[ns, UTC]")
    s = pd.concat([runs("near"), pd.read_parquet(RUN / "near_before_20240101.parquet")]).sort_index()
    s = s[~s.index.duplicated()]
    d = pd.DataFrame({"start": o.index, "spread": (o.sip - o["mid"]).values, "niv": o.niv.values})
    d.loc[d.spread.abs() < 1e-6, "spread"] = 0.
    hr = o.index.floor("h")
    d["we"], d["de"] = o.wind.values - w.wind_op.reindex(hr).values, o.demand.values - w.demand_op.reindex(hr).values
    k = 5
    d["niv_last"], d["niv_mean"] = d.niv.shift(k), d.niv.shift(k).rolling(4, min_periods=2).mean()
    d["spread_mean"] = d.spread.shift(k).rolling(4, min_periods=2).mean()
    d["wind_err"], d["demand_err"] = d.we.shift(k).rolling(4, min_periods=2).mean(), d.de.shift(k).rolling(4, min_periods=2).mean()
    loc = o.index.tz_convert(UK)
    a = 2 * np.pi * (loc.hour * 2 + loc.minute // 30) / 48
    d["s1"], d["c1"] = np.sin(a), np.cos(a)
    d["gap"] = s.price.reindex(hr).values - o.da.values
    d["spare"], d["slope"] = s.spare.reindex(hr).values, s.slope.reindex(hr).clip(upper=60).values
    d["niv_slope"] = d.niv_last * d.slope / 10
    return d


def imbalance_walk(d, cols, first, last, edge=.15):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    out = []
    for m in pd.date_range(first, last, freq="MS", tz="UTC"):
        tr = d[(d.start < m - pd.Timedelta(hours=3)) & (d.start >= m - pd.DateOffset(years=2)) & d.spread.notna() & (d.spread != 0)]
        te = d[(d.start >= m) & (d.start < m + pd.offsets.MonthBegin(1)) & (d.start < END) & d.spread.notna()].copy()
        f = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(tr[cols].fillna(0), tr.spread > 0)
        te["prob"] = f.predict_proba(te[cols].fillna(0))[:, 1]
        out.append(te)
    x = pd.concat(out)
    e = x.prob - .5
    x["pos"] = np.where(e.abs() > edge, np.sign(e) * 50 * np.clip((e.abs() - edge) / .15, .3, 1), 0.)
    x["pnl"] = x.pos * .5 * x.spread - x.pos.abs() * .5
    return x


def score_imbalance(years):
    d = imbalance_table()
    a = imbalance_walk(d, IMB, f"{years[0]}-01-01", f"{years[-1]}-12-01")
    b = imbalance_walk(d, IMB + IMBX, f"{years[0]}-01-01", f"{years[-1]}-12-01")
    da, db = (x.groupby(x.start.dt.date).pnl.sum() for x in (a, b))
    best = lambda d, n: round(float(d.sum() - d.nlargest(n).sum()))
    return {"without_less_best_day": best(da, 1), "with_less_best_day": best(db, 1), "without": round(a.pnl.sum()), "with": round(b.pnl.sum()), "gain_t": t_stat(db - da), "t_without": t_stat(da), "t_with": t_stat(db),
            "mwh_without": round(a.pos.abs().sum() / 2), "mwh_with": round(b.pos.abs().sum() / 2),
            "by_year": {int(y): [round(a[a.start.dt.year == y].pnl.sum()), round(b[b.start.dt.year == y].pnl.sum())] for y in years}}


def score(years):
    val = years == [2024]
    choice = {} if val else json.loads((RES / "choices.json").read_text())
    r = {"years": years, "explain": score_explain(years)}
    x0 = table()
    if val:
        z = within(x0, years)
        choice["level_weight"] = float(min((0., .25, .5, .75, 1.), key=lambda w: (z.st + w * z.level - z.da).abs().mean()))
    x, p = predictors(x0, choice["level_weight"])
    x, p = within(x, years), within(p, years)
    x = x.reindex(p.index)
    keep = p.notna().all(axis=1) & x.da.notna()
    r["forecast"] = {n: err(p[n][keep], x.da[keep]) for n in p}
    r["forecast_by_year"] = {n: {int(y): round((p[n] - x.da)[keep & (x.day.dt.year == y)].abs().mean(), 2) for y in years} for n in p}
    e = {n: (p[n] - x.da)[keep].abs().groupby(x.day[keep]).mean() for n in p}
    r["adds"] = {"lower_error": round(1 - r["forecast"]["trees_stack"]["mae"] / r["forecast"]["trees"]["mae"], 4), "t": t_stat(e["trees"] - e["trees_stack"]),
                 "stack_vs_linear_t": t_stat(e["linear"] - e["stackL"]), "stack_vs_linear_lags_t": t_stat(e["linear_lags"] - e["stackL"])}
    # tight hours: the tenth with least spare capacity according to the stack
    tight = keep & (x.spare <= x.spare[keep].quantile(.1))
    r["tight"] = {n: err(p[n][tight], x.da[tight])["mae"] for n in p}
    if val:
        grid = {(n, thr): trade(p[n], x, thr) for n in ("stackL", "trees_stack") for thr in (3, 5, 10, 15, 20)}
        r["trade_grid"] = {f"{n} {thr}": v for (n, thr), v in grid.items()}
        n, thr = max((k for k, v in grid.items() if v["mwh"] > 300), key=lambda k: grid[k]["t"])
        choice["trade"] = [n, thr]
        (RES / "choices.json").write_text(json.dumps(choice, indent=1))
    n, thr = choice["trade"]
    r["trade"] = {"signal": n, "threshold": thr, **trade(p[n], x, thr), "without_stack": trade(p.trees, x, thr)}
    r["imbalance"] = score_imbalance(years)
    r["choices"] = choice
    name = "-".join(map(str, years))
    (RES / f"score_{name}.json").write_text(json.dumps(r, indent=1, default=float))
    pd.concat([p.add_prefix("f_"), x[["da", "mid", "spare", "slope", "resid", "F"]]], axis=1).to_parquet(RUN / f"scored_{name}.parquet")
    return r


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    years = [int(a) for a in sys.argv[2:]]
    if sys.argv[1] == "fit":
        fit(years)
    elif sys.argv[1] == "again":
        clear_again()
    else:
        print(json.dumps(score(years), indent=1, default=float))
