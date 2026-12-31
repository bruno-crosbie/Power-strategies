"""Reservoir levels 1 to 26 weeks ahead for seven countries. Models H0 to H3 of RULES.md. Writes data/hydro_fc.parquet."""
import sys
import numpy as np
import pandas as pd
from data import BASIN, CC, DATA
from nuclear import HOR, tstat

H = np.arange(1, 27)
rng = np.random.default_rng(2)


def series():
    lv = pd.read_parquet(DATA / "levels.parquet")
    for c, f in (("NO", "no_long"), ("CH", "ch_long")):
        s = pd.read_parquet(DATA / f"{f}.parquet")[c]; s.index = s.index - pd.to_timedelta((s.index.dayofweek + 1) % 7, unit="D")
        s = s[~s.index.duplicated()]; lv = lv.reindex(lv.index.union(s.index)); lv[c] = lv[c].fillna(s)
    lv = lv.reindex(pd.date_range(lv.index[0], lv.index[-1], freq="7D"))
    return lv.interpolate(limit=2, limit_area="inside")


def states(until=None):
    """Weekly weather states (week ends on Tuesday, two days after the level) by country."""
    w = pd.read_parquet(DATA / "weather.parquet"); out = {}
    for c in CC:
        x = pd.concat([w[b] for b in BASIN[c]]).groupby(level=0).mean()
        # degree-day snow store, in days of normal rain; stations sit below the catchments, so the temperature is lowered
        T, P = (x.t.fillna(0) + x.tn).values - LAPSE[c], x.p.fillna(1).values
        out[c] = pd.DataFrame({"t": x.t.fillna(0), "tabs": T, "p": x.p, "snow_obs": x.snow, "store": bucket(T[None], P[None], np.zeros(1), 0.45)[0][0]}, index=x.index)
        out[c] = out[c][:x.p.last_valid_index()]
        if until is not None and out[c].index[-1] < until:            # no station report yet: normal weather
            z = out[c].reindex(pd.date_range(out[c].index[0], until)); g = z.t.isna(); doy = z.index.dayofyear
            tn = (out[c].tabs - out[c].t)[:"2018"]; tn = tn.groupby(tn.index.dayofyear).mean(); z.loc[g, "tabs"] = tn.reindex(doy[g]).values; z.loc[g, "t"] = 0.0; z.loc[g, "p"] = 1.0; out[c] = z
    return out


LAPSE = {"NO": 3.0, "SE": 2.0, "FI": 2.0, "CH": 6.0, "AT": 4.0, "FR": 6.0, "IT": 6.0}


def bucket(T, P, s0, ddf):
    """Snow store and water released each day. T and P are (paths, days)."""
    S, Q = np.empty_like(T), np.empty_like(T); s = s0.copy()
    for i in range(T.shape[1]):
        cold = np.clip((1.5 - T[:, i]) / 3, 0, 1); s = s + P[:, i] * cold
        m = np.minimum(s, ddf * np.clip(T[:, i], 0, None)); s = s - m
        S[:, i], Q[:, i] = s, P[:, i] * (1 - cold) + m
    return S, Q


def normal(s, d, years=15):
    """Average level by week of the year from complete past years."""
    x = s[:d - pd.Timedelta(days=1)].dropna(); x = x[x.index > d - pd.DateOffset(years=years)]
    k = np.arange(1, 4); f = lambda i: np.column_stack([np.ones(len(i))] + [g(2 * np.pi * k_ * i.dayofyear.values / 365.25) for k_ in k for g in (np.sin, np.cos)])
    b = np.linalg.lstsq(f(x.index), x.values, rcond=None)[0]
    return lambda i: f(pd.DatetimeIndex(i)) @ b


def features(s, w, dates, norm):
    """State known at each decision: level departure, its recent change, snow, rain, temperature."""
    a = pd.Series(s.values - norm(s.index), s.index)
    f = pd.DataFrame({"a": a, "da": a - a.shift(4)})
    x = w.copy(); x.index = x.index - pd.Timedelta(days=2)
    snow = x.store.rolling(7).mean(); doy = x.index.dayofyear
    old = snow[:"2018"]; ns = old.groupby(old.index.dayofyear).mean().rolling(21, center=True, min_periods=1).mean()
    f["snow"] = (snow - ns.reindex(doy).values).reindex(f.index) / ns.max()
    o = x.snow_obs.rolling(7, min_periods=1).mean(); oo = o[:"2018"]; no = oo.groupby(oo.index.dayofyear).mean().rolling(21, center=True, min_periods=1).mean()
    f["obs"] = (o - no.reindex(doy).values).reindex(f.index)
    f["rain"] = (x.p.rolling(28, min_periods=14).mean() - 1).reindex(f.index)
    f["temp"] = x.t.rolling(14).mean().reindex(f.index) / 5
    return f.reindex(dates)


def ridge(X, y, lam):
    sd = X.std(0) + 1e-9; Z = X / sd
    return np.linalg.solve(Z.T @ Z + lam * len(y) * np.eye(Z.shape[1]), Z.T @ y) / sd


def one(c, s, w, first="2018-01-07"):
    dates = s.dropna().index; dec = dates[dates >= first]; rows = []
    wk = w.copy(); wk.index = wk.index - pd.Timedelta(days=2); day0 = wk.index[0]
    T, P = wk.tabs.values, wk.p.fillna(1).values
    par = None
    for d in dec:
        if par is None or (d.month in (1, 7) and d.day <= 7):       # refit twice a year
            norm = normal(s, d); F = features(s, w, dates, norm)
            Y = {h: s.shift(-h).reindex(dates).values - norm(dates + pd.Timedelta(days=7 * h)) for h in H}
            ph = 2 * np.pi * dates.dayofyear.values / 365.25; se = np.column_stack([np.ones(len(ph)), np.sin(ph), np.cos(ph)])
            par = {}
            G = F.fillna({"obs": 0, "snow": 0, "rain": 0, "temp": 0}).values
            X1, X2 = G[:, :1, None] * se[:, None, :], G[:, :, None] * se[:, None, :]
            X1, X2 = X1.reshape(len(G), -1), X2.reshape(len(G), -1)
            for h in H:
                ok = (dates + pd.Timedelta(days=7 * int(h)) < d) & ~np.isnan(Y[h]) & ~np.isnan(G).any(1)
                par[h] = ridge(X1[ok], Y[h][ok], .02), ridge(X2[ok], Y[h][ok], .05), Y[h][ok]
                r = Y[h][ok] - X2[ok] @ par[h][1]; q = np.abs(((dates[ok].dayofyear.values - 1) // 91.4))
                par[h] += ({k: np.quantile(r[q == k] if (q == k).sum() > 20 else r, [.05, .1, .25, .75, .9, .95]) for k in range(5)},)
            h3 = fit3(s, wk, d)
        i = dates.get_loc(d); g = G[i]
        if np.isnan(g).any(): continue
        tgt = d + pd.to_timedelta(7 * H, unit="D"); nn, now = norm(tgt), s[d]
        e3 = run3(h3, wk, d, now) if d + pd.Timedelta(days=0) <= wk.index[-1] else np.full((1, 26), np.nan)
        qb = int((d.dayofyear - 1) // 91.4)
        m1, m2 = (np.array([X[i] @ par[h][j] for h in H]) for X, j in ((X1, 0), (X2, 1)))
        Q = np.array([par[h][3][qb] for h in H])
        rows.append(pd.DataFrame({"c": c, "dec": d + pd.Timedelta(days=4), "h": H, "week": tgt, "now": now, "normal": nn, "actual": s.reindex(tgt).values,
                                  "H0": now + nn - norm([d])[0], "H1": nn + m1, "H2": nn + m2, "H3": e3.mean(0),
                                  **{f"q{k}": nn + m2 + Q[:, j] for j, k in enumerate([5, 10, 25, 75, 90, 95])}, "snow": g[2], "rain": g[4]}))
    return pd.concat(rows)


def fit3(s, wk, d):
    """Weekly level change = share of released water less a seasonal draw that rises with the level. Melt rate chosen on past weeks."""
    best = None; x = s[:d - pd.Timedelta(days=1)].dropna(); dy = x.diff().where(x.index.to_series().diff().dt.days == 7)
    cut = wk[:d - pd.Timedelta(days=1)]; k = np.arange(1, 4)
    for ddf in (.25, .45, .8):
        Q = pd.Series(bucket(cut.tabs.values[None], cut.p.fillna(1).values[None], np.zeros(1), ddf)[1][0], cut.index).rolling(7).mean()
        q2 = Q.shift(7)
        z = pd.DataFrame({"y": dy, "q": Q.reindex(dy.index), "q2": q2.reindex(dy.index), "l": x.shift(1)}).dropna()
        z = z[z.index > d - pd.DateOffset(years=15)]
        A = design3(z.index, z.q.values, z.q2.values, z.l.values); b = np.linalg.solve(A.T @ A + 1e-3 * len(z) * np.diag([0] + [.01] * (A.shape[1] - 1)), A.T @ z.y.values)
        sse = ((z.y - A @ b) ** 2).mean()
        if best is None or sse < best[0]: best = sse, ddf, b
    return best


def design3(i, q, q2, l):
    ph = 2 * np.pi * i.dayofyear.values / 365.25; F = [g(k * ph) for k in (1, 2, 3) for g in (np.sin, np.cos)]
    return np.column_stack([np.ones(len(q)), *F, q, q2, l, *(q * f for f in F[:2]), *(l * f for f in F[:2])])


def run3(m, wk, d, now):
    _, ddf, b = m; a = wk[:d]; n = 182
    s0 = bucket(a.tabs.values[None, -700:], a.p.fillna(1).values[None, -700:], np.zeros(1), ddf)
    T, P = [], []
    for y in range(max(d.year - 20, 1995), d.year):                       # weather of each earlier year from the same date
        st = d - pd.DateOffset(years=d.year - y)
        z = wk[st + pd.Timedelta(days=1): st + pd.Timedelta(days=n)]
        if len(z) == n and z.index[-1] < d: T.append(z.tabs.values); P.append(z.p.fillna(1).values)
    T, P = np.array(T), np.array(P)
    Q = bucket(T, P, np.repeat(s0[0][:, -1], len(T)), ddf)[1].reshape(len(T), 26, 7).mean(2)
    prev = np.column_stack([np.full(len(T), s0[1][0, -7:].mean()), Q[:, :-1]]); L = np.full(len(T), now); out = np.empty((len(T), 26))
    for h in range(26):
        i = pd.DatetimeIndex([d + pd.Timedelta(days=7 * (h + 1))]); i = i.repeat(len(T))
        L = np.clip(L + design3(i, Q[:, h], prev[:, h], L) @ b, 0, 1.02); out[:, h] = L
    return out


def score(o, a, b, cols=("H0", "H1", "H2", "H3")):
    x = o[(o.dec >= a) & (o.dec < b)].dropna(subset=["actual", *cols])
    e = x[list(cols)].sub(x.actual, axis=0).abs().mul(100).assign(h=x.h, dec=x.dec, c=x.c)
    t = e[e.h.isin(HOR)].groupby("h")[list(cols)].mean()
    u = e[e.h.isin([4, 8, 13])]
    return t, u.groupby("c")[list(cols)].mean(), u.groupby(["dec", "c"])[list(cols)].mean().groupby("dec").mean()


if __name__ == "__main__":
    if "score" not in sys.argv:
        from concurrent.futures import ProcessPoolExecutor
        s, w = series(), states()
        with ProcessPoolExecutor(4) as ex:
            o = pd.concat(ex.map(one, CC, [s[c] for c in CC], [w[c] for c in CC]), ignore_index=True)
        o.to_parquet(DATA / "hydro_fc.parquet")
    o = pd.read_parquet(DATA / "hydro_fc.parquet")
    t, c, m = score(o, "2019-01-01", "2024-07-01"); mean = c.mean()
    print("development, mean absolute error, % of capacity\n", t.round(2), "\n", c.round(2), "\n", mean.round(3))
    if "test" in sys.argv:
        best = mean.idxmin(); t, c, m = score(o, "2025-01-01", "2027-01-01"); g = m.H0 - m[best]
        print("TEST\n", t.round(2), "\n", c.round(2), "\n", c.mean().round(3), "\nselected", best, "gain %.1f%%" % (100 * g.mean() / m.H0.mean()), "t %.2f" % tstat(g, 13))
