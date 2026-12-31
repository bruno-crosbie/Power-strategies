"""Models for each part of the US gas balance. Every fit uses only months published by the forecast date.

All flows are in Bcf/d. A forecast origin is the start of month `v`. EIA monthly data then end at v-3 (two-month publication lag).
"""
import numpy as np
import pandas as pd

import data as D

SEASONS = 2                   # harmonics in the state demand models
LAG = 3                       # months between the origin and the last published month
MONTH = pd.DateOffset(months=1)
FREEZE_STATES = {"TX": -4.0, "NM": -9.0, "OK": -7.0, "LA": -2.0, "AR": -5.0, "PA": -15.0, "WV": -13.0, "OH": -15.0, "ND": -29.0, "CO": -17.0, "WY": -22.0}


def ridge(X, y, lam=1e-3, w=None):
    """Least squares with a small penalty on standardised columns. The first column is the constant and is not penalised."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    w = np.ones(len(y)) if w is None else np.asarray(w, float)
    mu, sd = X[:, 1:].mean(0), X[:, 1:].std(0)
    sd[sd < 1e-9] = 1
    Z = np.c_[np.ones(len(y)), (X[:, 1:] - mu) / sd]
    P = lam * w.sum() * np.eye(Z.shape[1])
    P[0, 0] = 0
    b = np.linalg.solve(Z.T @ (Z * w[:, None]) + P, Z.T @ (y * w))
    out = np.r_[0, b[1:] / sd]
    out[0] = b[0] - out[1:] @ mu
    return out


def season(ix, k=1):
    t = 2 * np.pi * (ix.month - 0.5) / 12
    return [f(j * t) for j in range(1, k + 1) for f in (np.sin, np.cos)]


class Weather:
    """Monthly state degree days from daily state temperatures, with a normal for months not yet seen."""

    def __init__(self, tavg, tmin):
        self.hdd, self.cdd = D.degree_days(tavg)
        self.freeze = pd.DataFrame({s: (thr - tmin[s]).clip(lower=0) for s, thr in FREEZE_STATES.items()})
        self.tables = {}
        for k, x in (("hdd", self.hdd), ("cdd", self.cdd), ("freeze", self.freeze)):
            n = x.resample("MS").count().iloc[:, 0]
            self.tables[k] = x.resample("MS").mean()[n == n.index.days_in_month]

    def monthly(self, kind, months, origin=None, years=10):
        """Actual values. With an origin, months from the origin on use normals (mean of the last `years` years).
        With origin = (month, n), they use the weather of n years earlier instead."""
        t = self.tables[kind]
        if isinstance(origin, tuple):
            return pd.DataFrame({m: t.loc[m if m < origin[0] else m - pd.DateOffset(years=origin[1])] for m in months}).T
        if origin is None:
            return t.reindex(months)
        out = {}
        for m in months:
            if m < origin:
                out[m] = t.loc[m]
            else:
                past = t[(t.index.month == m.month) & (t.index < origin)]
                out[m] = past.iloc[-years:].mean()
        return pd.DataFrame(out).T


def by_state_fit(q, wx, last, window=60, cooling=False, lam=1e-3):
    """Residential, commercial or power demand of each state on its own degree days. Returns one coefficient row per state."""
    ix = q.index[(q.index <= last) & (q.index > last - window * MONTH)]
    h, h1, c = wx.monthly("hdd", ix), wx.monthly("hdd", ix - MONTH), wx.monthly("cdd", ix)
    trend = (ix.year * 12 + ix.month - (last.year * 12 + last.month)) / 12
    coef = {}
    for s in q.columns:
        y = q.loc[ix, s]
        ok = y.notna().values
        cols = [np.ones(len(ix)), h[s].values, h1[s].values, trend]
        if cooling:
            cols += [c[s].values, c[s].values ** 2 / 10]
        cols += season(ix, SEASONS)
        coef[s] = ridge(np.column_stack(cols)[ok], y[ok], lam)
    return pd.DataFrame(coef).T


def by_state_predict(coef, wx, months, last, origin=None, trend_cap=1.0, cooling=False):
    h, h1, c = (wx.monthly(k, x, origin) for k, x in (("hdd", months), ("hdd", months - MONTH), ("cdd", months)))
    out = {}
    for s, b in coef.iterrows():
        t = np.minimum((months.year * 12 + months.month - (last.year * 12 + last.month)) / 12, trend_cap)
        v = b[0] + b[1] * h[s].values + b[2] * h1[s].values + b[3] * t
        if cooling:
            v = v + b[4] * c[s].values + b[5] * c[s].values ** 2 / 10
        for j, w in enumerate(season(months, SEASONS)):
            v = v + b[4 + 2 * cooling + j] * w
        out[s] = np.maximum(v, 0)
    return pd.DataFrame(out, index=months)


def national_weather(wx, weights, months, origin=None):
    """Degree days weighted by each state's own gas use."""
    w = weights / weights.sum()
    return tuple((wx.monthly(k, months, origin)[w.index] * w).sum(axis=1) for k in ("hdd", "cdd"))


def industrial(m, wx, weights, last, months, origin=None, window=60):
    ix = m.index[(m.index <= last) & (m.index > last - window * MONTH)]

    def X(i, o):
        h, _ = national_weather(wx, weights, i, o)
        t = np.minimum((i.year * 12 + i.month - (last.year * 12 + last.month)) / 12, 1)
        return np.column_stack([np.ones(len(i)), h, t] + season(i))
    b = ridge(X(ix, None), m.ind[ix])
    fit = pd.Series(X(months, origin) @ b, months)
    recent = ix[-6:]
    return fit + (m.ind[recent] - X(recent, None) @ b).mean() * 0.5       # half of the recent average miss is carried forward


def freeze_effect(state_prod, wx, last):
    """Share of a state's output lost per freezing degree-day, pooled over states. Monthly data."""
    num = den = 0.0
    for s in FREEZE_STATES:
        y = state_prod[s].loc[:last].iloc[-132:].dropna()
        base = pd.concat([y.shift(1), y.shift(-1)], axis=1).mean(axis=1, skipna=False)
        d = ((y / base) - 1)
        f = wx.monthly("freeze", y.index)[s]
        fb = pd.concat([f.shift(1), f.shift(-1)], axis=1).mean(axis=1, skipna=False)
        z = pd.DataFrame({"d": d, "f": f - fb, "w": y}).dropna()
        z = z[z.d.abs() < 0.4]
        num += (z.w * z.f * z.d).sum()
        den += (z.w * z.f ** 2).sum()
    return min(num / den, 0.0)


def production(m, state_prod, wx, last, months, origin=None, damp=0.92, look=12):
    """Dry output: last underlying level plus a damped trend, less expected freeze losses."""
    beta = freeze_effect(state_prod, wx, last)
    share = state_prod[list(FREEZE_STATES)].loc[:last].iloc[-6:].mean() / state_prod.loc[:last].iloc[-6:].sum(axis=1).mean()
    loss = lambda i, o=None: (wx.monthly("freeze", i, o)[share.index] * share).sum(axis=1) * beta
    y = m.dry.loc[:last].iloc[-look - 1:]
    clean = y / (1 + loss(y.index))
    slope = np.polyfit(np.arange(len(clean)), clean, 1)[0]
    level = clean.iloc[-3:].mean() + slope
    n = np.array([(k.year - last.year) * 12 + k.month - last.month for k in months])
    drift = slope * (1 - damp ** n) / (1 - damp) * damp
    return pd.Series((level + drift) * (1 + loss(months, origin).values), months), beta


def seasonal_change(s, last, months, trend_months=3, window=5):
    """Level of the last three months, moved by the average seasonal shape of past years and part of the year-on-year change."""
    y = s.loc[:last]
    out = []
    now = y.iloc[-3:].mean()
    for k in months:
        shifts = []
        for j in range(1, window + 1):
            a, b = k - pd.DateOffset(years=j), last - pd.DateOffset(years=j)
            if a > last:
                a, b = a - pd.DateOffset(years=1), b - pd.DateOffset(years=1)
            ref = y.loc[b - 2 * MONTH:b].mean()
            if a in y.index and np.isfinite(ref):
                shifts.append(y[a] - ref)
        out.append(now + np.median(shifts))
    return pd.Series(out, months)


def lng_simple(m, last, months):
    """LNG exports without any project knowledge: latest level plus last year's average monthly growth, damped by half."""
    y = m.lng.loc[:last]
    growth = (y.iloc[-6:].mean() - y.iloc[-12:-6].mean()) / 6
    n = np.array([(k.year - last.year) * 12 + k.month - last.month for k in months])
    return pd.Series(y.iloc[-3:].mean() + 0.5 * growth * n, months)


def balancing(m, wx, weights, last, months, origin=None, window=60):
    """EIA's unexplained residual. It follows the change in cold between months, because bills are read through the month."""
    ix = m.index[(m.index <= last) & (m.index > last - window * MONTH)]

    def X(i, o):
        h, _ = national_weather(wx, weights, i, o)
        h1, _ = national_weather(wx, weights, i - MONTH, o)
        return np.column_stack([np.ones(len(i)), h.values, h.values - h1.values] + season(i, SEASONS))
    return pd.Series(X(months, origin) @ ridge(X(ix, None), m.balancing[ix], 0.02), months)


def forecast(m, states, wx, origin, months, known_weather=False, steo=None, gas_gen=None, keep=0.8, drawn=None, last=None, year=None, full=False):
    """Full balance for `months`, from data published by `origin`.

    The months between the last EIA month and the origin are also modelled, with their actual weather. Two things are already known about them:
    the change in storage (weekly report) and plant output (hourly grid data, from 2019). The average miss on each is carried
    forward, shrinking by `keep` every month. `steo` is EIA's Short-Term Energy Outlook of the origin month. It supplies the
    growth of output and the LNG exports, because a trend from past output did much worse in the development years.
    """
    last = origin - LAG * MONTH if last is None else last
    recent = pd.date_range(last + MONTH, origin - MONTH, freq="MS")
    ask, months = months, recent.append(months)
    o = None if known_weather else origin if year is None else (origin, year)
    ahead = np.array([max((k.year - origin.year) * 12 + k.month - origin.month + 1, 0) for k in months])
    out = pd.DataFrame(index=months)
    for k, code in (("res", 3010), ("com", 3020)):
        out[k] = by_state_predict(by_state_fit(states[code], wx, last), wx, months, last, o).sum(axis=1)
    out["power"] = by_state_predict(by_state_fit(states[3045], wx, last, cooling=True), wx, months, last, o, cooling=True).sum(axis=1)
    if gas_gen is not None and gas_gen.index[0] <= last - 11 * MONTH:
        rate = (m.power / gas_gen).loc[last - 11 * MONTH:last].mean()
        miss = (gas_gen.reindex(recent) * rate - out.power[recent]).mean()
        out["power"] += miss * np.where(ahead == 0, 1, keep ** ahead)
    w_ind, w_res = (states[c].loc[:last].iloc[-24:].mean() for c in (3035, 3010))
    out["ind"] = industrial(m, wx, w_ind, last, months, o)
    out["dry"], beta = production(m, states[9050], wx, last, months, o)
    out["lng"] = lng_simple(m, last, months)
    if steo is not None:                      # EIA's view of new wells and new LNG plants, as published at the origin
        growth = steo.dry.reindex(months) - steo.dry.get(last, np.nan)
        out["dry"] = (m.dry[last] + growth).fillna(out.dry)
        if "lng" in steo:
            out["lng"] = steo.lng.reindex(months).fillna(out.lng)
    out["net_mx"] = seasonal_change(m.net_mx, last, months)
    out["net_ca"] = seasonal_change(m.net_ca, last, months)
    r = m.loc[:last].iloc[-12:]
    out["lease"] = out.dry * (r.lease.sum() / r.dry.sum())
    core = out[["res", "com", "ind", "power"]].sum(axis=1) + out.lease
    out["pipe"] = core * (r["pipe"].sum() / (r.total - r["pipe"] - r.vehicle).sum())
    out["vehicle"] = r.vehicle.iloc[-3:].mean()
    out["other_imports"] = r.other_imports.mean()
    out["other_exports"] = (r.exp_pipe - r.exp_mx - r.exp_ca).mean()
    out["total"] = core + out["pipe"] + out.vehicle
    out["balancing"] = balancing(m, wx, w_res, last, months, o)
    supply = out.dry + out.net_ca + out.other_imports + out.balancing
    out["withdrawal"] = out.total + out.lng + out.net_mx + out.other_exports - supply
    out["storage_correction"] = 0.0
    if drawn is not None:
        miss = (drawn.reindex(recent) - out.withdrawal[recent]).mean()          # drawn: monthly change implied by the weekly reports
        out["storage_correction"] = miss * np.where(ahead == 0, 1, keep ** ahead)
        out["withdrawal"] += out.storage_correction
    out.attrs["freeze_beta"] = beta
    return out if full else out.loc[ask]          # full: also the months since the last EIA month


def drawn_from_weekly(weekly):
    """Average daily net withdrawal in each month, from weekly storage interpolated to days."""
    d = weekly.resample("D").interpolate()
    ends = d[d.index.is_month_end]
    x = -(ends.diff().iloc[1:])
    x.index = x.index.to_period("M").to_timestamp()
    return x / x.index.days_in_month


def usual(withdrawal, months, last, years=5):
    """Mean withdrawal of the same month in the previous five published years."""
    y = withdrawal.loc[:last]
    return pd.Series([np.mean([y[k - pd.DateOffset(years=j)] for j in range(1, years + 2) if k - pd.DateOffset(years=j) in y.index][:years]) for k in months], months)


def pulled_back(model, usual_draw, share=0.5):
    """Half of the gap between the model and the five-year average is kept. Prices pull storage back towards normal."""
    return usual_draw + share * (model - usual_draw)
