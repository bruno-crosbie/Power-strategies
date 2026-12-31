"""EU gas storage model. Storage draw = call (demand less pipelines and production) less LNG send-out. TWh per day."""
from pathlib import Path
import numpy as np, pandas as pd
DATA = Path(__file__).parent / "data"
BASE, ORIGINS = 15.5, [(11, 1), (12, 1), (1, 1), (2, 1), (3, 1)]
VERSIONS = {"V1": {}, "V2": {"shrink": .5}, "V3": {"season": True}, "V4": {"full": True}, "V5": {"season": True, "shrink": .5}}


def load():
    d = pd.read_csv(DATA / "daily.csv", parse_dates=["day"]).set_index("day")
    d["hdd"] = (BASE - d.temp).clip(lower=0)
    d["call"] = d.draw + d.lng
    d["pct"] = 100 * d.storage / d.capacity
    d["winter"] = np.where(d.index.month >= 10, d.index.year, d.index.year - 1)
    return d


def features(idx, hdd, prev, wind, pct=None):
    x = pd.DataFrame({"hdd": hdd, "prev": prev, "wind": wind}, index=idx)
    x["weekend"] = (idx.dayofweek >= 5).astype(float)
    x["holiday"] = (((idx.month == 12) & (idx.day >= 24)) | ((idx.month == 1) & (idx.day == 1))).astype(float)
    for m in (10, 12, 1, 2, 3): x[f"m{m}"] = (idx.month == m).astype(float)
    if pct is not None: x["pct"] = pct
    return x


def season(d): return d[d.index.month.isin([10, 11, 12, 1, 2, 3])]


def table(d, full=False):
    return features(d.index, d.hdd.values, d.hdd.shift(1).fillna(d.hdd).values, d.wind.values, d.pct.values if full else None)


def fit(d, winter, full=False, first=2015):
    """Coefficients from winters before this one, with one level for each winter."""
    t = season(d[(d.winter >= first) & (d.winter < winter)]).dropna(subset=["call", "hdd"])
    X = table(d.loc[t.index[0]:t.index[-1]], full).loc[t.index]
    L = pd.get_dummies(t.winter).astype(float)
    b = np.linalg.lstsq(np.c_[X.values, L.values], t.call.values, rcond=None)[0]
    k = X.shape[1]
    return pd.Series(b[:k], X.columns), pd.Series(b[k:], L.columns)


def slope(d, year):
    """Warming, C per year, from October to March means up to the last finished winter."""
    t = season(d[(d.winter >= 1991) & (d.winter < year)]).groupby("winter").temp.mean()
    return np.polyfit(t.index, t.values, 1)[0]


def replays(d, origin, end, winter):
    """Temperature and wind for the days ahead from each past winter, moved to this winter's climate."""
    n, out, s = (end - origin).days + 1, {}, slope(d, winter)
    for y in range(1991, winter):
        o = pd.Timestamp(origin.year - winter + y, origin.month, origin.day)
        w = d.loc[o - pd.Timedelta(days=1):].iloc[:n + 1]
        if len(w) == n + 1: out[y] = (w.temp.values + s * (winter - y), w.wind.values)
    return out


def lng_path(d, origin, end, winter, seasonal):
    base = d.lng[origin - pd.Timedelta(days=30):origin - pd.Timedelta(days=1)].mean()
    n = (end - origin).days + 1; p = np.full(n, base)
    if seasonal:
        ds = []
        for k in (1, 2, 3):
            o = origin - pd.DateOffset(years=k)
            ds.append(d.lng[o:].iloc[:n].values - d.lng[o - pd.Timedelta(days=30):o - pd.Timedelta(days=1)].mean())
        m = pd.Series(np.mean(ds, axis=0)).rolling(15, center=True, min_periods=1).mean().values
        p = np.maximum(p + m, 0)
    return p


def level(d, origin, beta, levels, winter, full, shrink):
    lo = max(origin - pd.Timedelta(days=60), pd.Timestamp(winter, 10, 1))
    r = d.loc[lo - pd.Timedelta(days=1):origin - pd.Timedelta(days=1)]
    x = table(r, full).iloc[1:]
    now = (r.call.iloc[1:] - x @ beta).mean()
    return now if not shrink else (1 - shrink) * now + shrink * levels.iloc[-2:].mean()


def run(d, origin, winter, version="V1", temps=None, wind=None, lng=None, gfs=None, spread=True, end=None, seed=0):
    """Forecast of storage at the end date. temps, wind, lng: supply actual values to split the error."""
    o = VERSIONS[version]; full, shrink = o.get("full", False), o.get("shrink", 0)
    end = end or pd.Timestamp(winter + 1, 3, 31)
    idx = pd.date_range(origin, end); y = d.loc[origin - pd.Timedelta(days=1)]
    beta, levels = fit(d, winter, full)
    a = level(d, origin, beta, levels, winter, full, shrink)
    L = lng_path(d, origin, end, winter, o.get("season", False)) if lng is None else lng
    W = replays(d, origin, end, winter) if temps is None else {0: (np.r_[y.temp, temps], np.r_[y.wind, wind])}
    paths = {}
    for k, (t, v) in W.items():
        t = t.copy(); t[0] = y.temp
        if gfs is not None: t[1:1 + len(gfs)] = gfs
        h = np.maximum(BASE - t, 0)
        c = (features(idx, h[1:], h[:-1], v[1:]) @ beta.drop("pct", errors="ignore")).values + a
        if full:
            s, q = y.storage, []
            for i in range(len(idx)):
                s = np.clip(s - (c[i] + beta.pct * 100 * s / y.capacity - L[i]), 0, y.capacity); q.append(s)
            paths[k] = np.array(q)
        else: paths[k] = y.storage - np.cumsum(c - L)
    P = pd.DataFrame(paths, index=idx)
    r = {"paths": P, "point": max(P.iloc[-1].median(), 0), "lng": L, "level": a, "beta": beta}
    if spread:
        sd = balance_error(d, origin, winter, version)
        z = np.random.default_rng(seed).standard_normal(400) * sd * len(idx)
        sims = np.maximum(P.iloc[-1].values[:, None] + z[None, :], 0).ravel()
        r |= {"sd": sd, "sims": sims, "p10": np.quantile(sims, .1), "p90": np.quantile(sims, .9)}
    return r


def balance_error(d, origin, winter, version):
    """Spread of the average daily error in call less LNG on earlier winters, with the weather known. TWh per day."""
    e = []
    for w in range(2016, winter):
        o = pd.Timestamp(origin.year - winter + w, origin.month, origin.day); end = pd.Timestamp(w + 1, 3, 31)
        x = d.loc[o:end]
        if w - 2015 < 1: continue
        f = run(d, o, w, version, temps=x.temp.values, wind=x.wind.values, spread=False)
        e.append((f["paths"].iloc[-1, 0] - x.storage.iloc[-1]) / len(x))
    return float(np.sqrt(np.mean(np.square(e)))) if e else .5


def baselines(d, origin, winter):
    end = pd.Timestamp(winter + 1, 3, 31); p0, cap = d.pct[origin - pd.Timedelta(days=1)], d.capacity[origin - pd.Timedelta(days=1)]
    fall, rec = [], []
    for k in range(1, 6):
        o, e = origin - pd.DateOffset(years=k), end - pd.DateOffset(years=k)
        fall.append(d.pct[o - pd.Timedelta(days=1)] - d.pct[e]); rec.append(d.pct[o - pd.Timedelta(days=31)] - d.pct[o - pd.Timedelta(days=1)])
    now, avg = d.pct[origin - pd.Timedelta(days=31)] - p0, np.mean(rec)
    q = np.clip(now / avg, .5, 2) if avg > .5 else 1.0
    return {n: max(v, 0) * cap / 100 for n, v in {"B1": p0 - np.mean(fall), "B2": p0 - fall[0], "B3": p0 - q * np.mean(fall)}.items()}


def origin_date(w, m): return pd.Timestamp(w + (m < 10), m, 1)
