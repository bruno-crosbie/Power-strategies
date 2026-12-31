"""Does the weather engine help the power models? Three checks. Choices are made on 2022-2024, then 2025-2026 is scored once.

  A  day-ahead price forecast at 09:00: operator forecasts as inputs against engine forecasts as inputs
  B  imbalance direction 90 minutes ahead: recent market inputs with and without the engine's expected operator miss
  C  selling or buying day-ahead against the later market index when the engine disagrees with the operator
"""
from __future__ import annotations

import numpy as np
import pandas as pd

UK = "Europe/London"


def t_stat(d, lags=7):
    d = pd.Series(d).dropna()
    v = d.var() + 2 * sum((1 - k / (lags + 1)) * d.cov(d.shift(k)) for k in range(1, lags + 1))
    return round(float(d.mean() / np.sqrt(v / len(d))), 2) if v > 0 else 0.


# ---------------------------------------------------------------- A: day-ahead price
def price_table(h, am, source):
    """Hourly rows with prices known at 09:00 on D-1 and one set of weather inputs. source: 'op' or 'p'."""
    t = h.index
    loc = t.tz_convert(UK)
    d = pd.DataFrame({"t": t, "day": loc.tz_localize(None).normalize(), "hr": loc.hour, "da": h.da.values}).drop_duplicates(["day", "hr"])
    for n in ("wind", "demand", "residual", "solar"):
        d[n] = am[n][source].reindex(d.t).values
    if source == "p":
        d["miss"] = am["residual"]["miss"].reindex(d.t).values
    g = d.groupby("day")
    d["r_max"], d["r_min"], d["r_mean"] = g.residual.transform("max"), g.residual.transform("min"), g.residual.transform("mean")
    piv, rp = d.pivot(index="day", columns="hr", values="da"), d.pivot(index="day", columns="hr", values="residual")
    key = pd.MultiIndex.from_frame(d[["day", "hr"]])
    for k in (1, 2, 7):
        s, r = piv.copy(), rp.copy()
        s.index, r.index = s.index + pd.Timedelta(days=k), r.index + pd.Timedelta(days=k)
        d[f"da{k}"], d[f"r{k}"] = s.stack().reindex(key).values, r.stack().reindex(key).values
    m = piv.mean(axis=1)
    d["m1"], d["m7"] = d.day.map(m.shift(1, freq="D")), d.day.map(m.rolling(7, min_periods=4).mean().shift(1, freq="D"))
    d["rm7"] = d.day.map(rp.mean(axis=1).rolling(7, min_periods=4).mean().shift(1, freq="D"))
    d["dow"], d["month"] = d.day.dt.dayofweek, d.day.dt.month
    return d


def price_forecast(d, first="2022-01-01"):
    """Gradient-boosted trees for price minus its 7-day mean, refitted monthly on the last two years."""
    from lightgbm import LGBMRegressor
    X = [c for c in d.columns if c not in ("t", "day", "da")]
    x = d.dropna(subset=["m7", "residual"]).copy()
    x["y"] = x.da - x.m7
    out = []
    for m in pd.date_range(first, x.day.max(), freq="MS"):
        tr = x[(x.day < m - pd.Timedelta(days=1)) & (x.day >= m - pd.DateOffset(years=2)) & x.y.notna()]
        te = x[(x.day >= m) & (x.day < m + pd.offsets.MonthBegin(1))]
        if len(te) and len(tr) > 4000:
            f = LGBMRegressor(n_estimators=250, learning_rate=.04, num_leaves=15, min_child_samples=40, subsample=.8, subsample_freq=1,
                              colsample_bytree=.8, verbose=-1, n_jobs=4, random_state=0, objective="huber", alpha=60.).fit(tr[X], tr.y)
            out.append(te.assign(pred=f.predict(te[X]) + te.m7))
    return pd.concat(out)


def check_price(h, am, years):
    a, b = (price_forecast(price_table(h, am, s)).set_index("t") for s in ("op", "p"))
    e = pd.DataFrame({"day": a.day, "a": (a.pred - a.da).abs(), "b": (b.pred.reindex(a.index) - a.da).abs()}).dropna()
    out = {}
    for n, (y0, y1) in years.items():
        x = e[(e.day.dt.year >= y0) & (e.day.dt.year <= y1)]
        g = x.groupby("day")[["a", "b"]].mean()
        out[n] = {"hours": len(x), "mae_operator_inputs": round(x.a.mean(), 2), "mae_engine_inputs": round(x.b.mean(), 2), "t": t_stat(g.a - g.b)}
    return out


# ---------------------------------------------------------------- B: imbalance direction
BASE = ["niv_last", "niv_mean", "spread_mean", "wind_err", "demand_err", "s1", "c1"]
EXTRA = {"base": [], "+ expected operator miss": ["gap_r"], "+ wind and demand parts": ["gap_w", "gap_d"], "+ miss and its size": ["gap_r", "size"]}


def imbalance_table(hh, now):
    """Half-hourly rows, decision 90 minutes before the start. The latest known half-hour started 150 minutes before.
    Engine inputs use the forecast made 2 hours before the hour, which is always earlier than the decision."""
    d = pd.DataFrame({"start": hh.index, "spread": (hh.sip - hh.mid).values, "niv": hh.niv.values})
    d.loc[d.spread.abs() < 1e-6, "spread"] = 0.
    hr = d.start.dt.floor("h")
    w, x = now["wind"], now["demand"]
    d["gap_w"], d["gap_d"] = hr.map(w["p"] - w["op"]).values, hr.map(x["p"] - x["op"]).values
    d["gap_r"], d["size"] = d.gap_d - d.gap_w, hr.map(now["residual"]["miss"]).values
    d["we"], d["de"] = hh.wind.values - hr.map(w["op"]).values, hh.demand.values - hr.map(x["op"]).values
    k = 5
    d["niv_last"], d["niv_mean"] = d.niv.shift(k), d.niv.shift(k).rolling(4, min_periods=2).mean()
    d["spread_mean"] = d.spread.shift(k).rolling(4, min_periods=2).mean()
    d["wind_err"], d["demand_err"] = d.we.shift(k).rolling(4, min_periods=2).mean(), d.de.shift(k).rolling(4, min_periods=2).mean()
    loc = d.start.dt.tz_convert(UK)
    a = 2 * np.pi * (loc.dt.hour * 2 + loc.dt.minute // 30) / 48
    d["s1"], d["c1"] = np.sin(a), np.cos(a)
    return d


def imbalance_walk(d, cols, edge, first, last, years=2):
    """Logistic regression refitted monthly on the last two years. 50 MW scaled by confidence, 1 GBP/MWh cost."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    out = []
    for m in pd.date_range(first, last, freq="MS", tz="UTC"):
        tr = d[(d.start < m - pd.Timedelta(hours=3)) & (d.start >= m - pd.DateOffset(years=years)) & d.spread.notna() & (d.spread != 0)]
        te = d[(d.start >= m) & (d.start < m + pd.offsets.MonthBegin(1)) & d.spread.notna()].copy()
        if not len(te):
            continue
        f = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(tr[cols].fillna(0), tr.spread > 0)
        te["prob"] = f.predict_proba(te[cols].fillna(0))[:, 1]
        out.append(te)
    x = pd.concat(out)
    e = x.prob - .5
    x["pos"] = np.where(e.abs() > edge, np.sign(e) * 50 * np.clip((e.abs() - edge) / .15, .3, 1), 0.)
    x["pnl"] = x.pos * .5 * x.spread - x.pos.abs() * .5
    return x


def check_imbalance(d, edge, first, last, variants=EXTRA):
    out, base = {}, None
    for n, extra in variants.items():
        x = imbalance_walk(d, BASE + extra, edge, first, last)
        day = x.groupby(x.start.dt.date).pnl.sum()
        nz = x[x.spread != 0]
        base = day if base is None else base
        out[n] = {"pnl": round(x.pnl.sum()), "t": t_stat(day), "gain_t": t_stat(day - base) if n != "base" else None, "mwh": round((x.pos.abs() * .5).sum()),
                  "after_3_more": round(x.pnl.sum() - 1.5 * x.pos.abs().sum()),
                  "by_year": {int(k): round(v) for k, v in x.groupby(x.start.dt.year).pnl.sum().items()},
                  "logloss": round(float(-np.log(np.where(nz.spread > 0, nz.prob, 1 - nz.prob)).mean()), 5),
                  "right": round(float(((nz.prob > .5) == (nz.spread > 0)).mean()), 4)}
    return out


# ---------------------------------------------------------------- C: engine against the operator, day-ahead to market index
def check_gap(h, am, thr, years, cost=1.):
    r = am["residual"]
    g = (r["p"] - r["op"]).reindex(h.index)                                 # more residual demand than published: buy day-ahead, sell later
    pay = h.mid - h.da
    pos = np.sign(g).where(g.abs() > thr, 0.)
    x = (pos * pay - pos.abs() * cost).where(pay.notna() & g.notna())
    out = {}
    for n, (a, b) in years.items():
        y = x[(x.index.year >= a) & (x.index.year <= b)]
        m = pos.reindex(y.index).abs().sum()
        out[n] = {"mwh_per_mw": int(m), "gbp_per_mwh": round(float(y.sum() / max(m, 1)), 2), "t": t_stat(y.groupby(y.index.date).sum()),
                  "by_year": {int(k): round(float(v)) for k, v in y.groupby(y.index.year).sum().items()}}
    return out


# ---------------------------------------------------------------- D: range of the market index around the day-ahead price
def range_table(h, noon):
    t = h.index
    loc = t.tz_convert(UK)
    d = pd.DataFrame({"t": t, "day": loc.tz_localize(None).normalize(), "hr": loc.hour, "dow": loc.dayofweek, "da": h.da.values, "gap": (h.mid - h.da).values})
    d = d.drop_duplicates(["day", "hr"])
    a = d.assign(g=d.gap.abs()).groupby("day").g.mean()
    d["vol7"], d["vol30"] = d.day.map(a.rolling(7, min_periods=4).mean().shift(2, freq="D")), d.day.map(a.rolling(30, min_periods=10).mean().shift(2, freq="D"))
    d["da_dev"] = d.da - d.groupby("day").da.transform("mean")
    r = noon["residual"]
    d["r_op"], d["w_op"] = r["op"].reindex(d.t).values, noon["wind"]["op"].reindex(d.t).values
    d["r"], d["miss"], d["gap_r"] = r["p"].reindex(d.t).values, r["miss"].reindex(d.t).values, (r["p"] - r["op"]).reindex(d.t).values
    d["wmiss"], d["smiss"] = noon["wind"]["miss"].reindex(d.t).values, noon["solar"]["miss"].reindex(d.t).values
    return d


def check_range(d, years, first="2022-01-01"):
    from lightgbm import LGBMRegressor
    base = ["hr", "dow", "da", "da_dev", "vol7", "vol30", "r_op", "w_op"]
    sets = {"operator inputs": base, "engine inputs": base + ["r", "gap_r", "miss", "wmiss", "smiss"]}
    x = d.dropna(subset=["gap", "vol30", "r", "r_op"]).copy()
    qs = (.1, .5, .9)
    parts = []
    for m in pd.date_range(first, x.day.max(), freq="MS"):
        tr = x[(x.day < m - pd.Timedelta(days=1)) & (x.day >= m - pd.DateOffset(years=2))]
        te = x[(x.day >= m) & (x.day < m + pd.offsets.MonthBegin(1))].copy()
        if len(tr) < 3000 or not len(te):
            continue
        for n, X in sets.items():
            for q in qs:
                f = LGBMRegressor(n_estimators=120, learning_rate=.05, num_leaves=8, min_child_samples=150, subsample=.7, subsample_freq=1, colsample_bytree=.7,
                                  objective="quantile", alpha=q, verbose=-1, n_jobs=4, random_state=0).fit(tr[X], tr.gap)
                te[f"{n}|{q}"] = f.predict(te[X])
        parts.append(te)
    x = pd.concat(parts)
    out = {}
    for n, (a, b) in years.items():
        y = x[(x.day.dt.year >= a) & (x.day.dt.year <= b)]
        loss, res = {}, {}
        for s in sets:
            l = {q: np.maximum(q * (y.gap - y[f"{s}|{q}"]), (q - 1) * (y.gap - y[f"{s}|{q}"])) for q in qs}
            loss[s] = sum(l.values()).groupby(y.day).mean()
            res[s] = {"loss": round(float(sum(v.mean() for v in l.values())), 3), "tails": round(float(l[.1].mean() + l[.9].mean()), 3),
                      "cover80": round(float(((y.gap >= y[f"{s}|0.1"]) & (y.gap <= y[f"{s}|0.9"])).mean()), 3)}
        res["t"] = t_stat(loss["operator inputs"] - loss["engine inputs"])
        out[n] = res
    return out
