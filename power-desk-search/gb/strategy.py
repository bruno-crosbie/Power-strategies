"""GB desk: day-ahead auction against cash-out.

auction_cashout      two limit orders per hour in the N2EX day-ahead auction (buy below p_buy, sell above p_sell), left
                     open and settled at the Elexon system price. No intraday fill is assumed.
auction_cashout_plus the same orders plus one revision 8.5 h before each hour, traded over the last 8 h of the session at
                     the market index price (MID) and settled at the system price.

fetch(start, end, data_dir)      downloads (monthly files, resumable)
run(data_dir, start, end)        {name: daily frame with gross, cost, mwh}, per 1 MW of maximum position, in pounds
positions(data_dir, start, end)  the orders. Nothing in them uses the auction price of the day traded.
All times inside are UTC. A delivery day runs 23:00 to 23:00 UK time, as in the auction.
"""
import glob, io, json, os, sys, urllib.parse
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import desk

ELX = "https://data.elexon.co.uk/bmrs/api/v1/"
NESO = "https://api.neso.energy/api/3/action/datastore_search_sql?sql="
DA_ID = "4f27eea5-7038-4f73-9740-e3e4ad47c26a"
SOLAR_ID = {2021: "794107f5-8567-4b32-ae3a-6817fec73e5c", 2022: "07b0b42c-5152-4fc5-bcd1-e10ec8ec07de",
            2023: "26c9ef64-ce43-4e22-b984-ef013636aacb", 2024: "06abd00a-ef6b-488b-9b6d-5e08fdc0c890",
            2025: "fc13df13-2dad-4a1c-b9e3-4569efba4955", 2026: "31861619-0b86-47ba-bac2-d008a760af54"}
NESO_PACKAGE = "https://api.neso.energy/api/3/action/package_show?id=embedded-wind-and-solar-forecasts"
UK = "Europe/London"
C_DA, C_MID = 0.50, 1.00      # pounds per MWh: auction leg into cash-out; intraday leg
TH_A, TH_B = 2.0, 5.0         # smallest expected gain that is traded, pounds per MWh
W_B = 2.0                     # MW traded in the revision per MW of auction limit
FIRST_DATA = "2021-09-01"


# ------------------------------------------------------------------ download
def _json(url):
    r = desk.get(url, region="gb")
    if r is None:
        return []
    j = json.loads(r)
    return j["data"] if isinstance(j, dict) and "data" in j else j


_z = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
_t = lambda s: pd.to_datetime(s, format="ISO8601", utc=True).dt.tz_localize(None).astype("datetime64[ns]")


def _windows(a, b, n):
    end, out = b + pd.Timedelta(hours=23, minutes=59), []
    while a < end:
        out.append((a, min(a + pd.Timedelta(days=n) - pd.Timedelta(minutes=1), end)))
        a += pd.Timedelta(days=n)
    return out


def _sip(a, b):
    d = pd.DataFrame(_json(f"{ELX}balancing/settlement/system-prices/{a:%Y-%m-%d}"))
    return None if d.empty else pd.DataFrame({"t": _t(d.startTime), "sip": d.systemSellPrice.astype(float), "niv": d.netImbalanceVolume.astype(float)})


def _mid(a, b):
    d = pd.DataFrame(_json(f"{ELX}datasets/MID/stream?from={_z(a)}&to={_z(b)}&dataProviders=APXMIDP"))
    return None if d.empty else pd.DataFrame({"t": _t(d.startTime), "mid": d.price.astype(float), "vol": d.volume.astype(float)})


def _da(a, b):
    q = f'SELECT "Date","Delivery Period","Price" FROM "{DA_ID}" WHERE "Date">=\'{a:%Y-%m-%d}\' AND "Date"<=\'{b:%Y-%m-%d}\''
    d = pd.DataFrame(_json(NESO + urllib.parse.quote(q))["result"]["records"])
    if d.empty:
        return None
    # the file is in UTC: 24 rows on every clock-change day, and hourly shape matches MID at zero shift in both seasons
    t = pd.to_datetime(d["Date"].str[:10]) + pd.to_timedelta(d["Delivery Period"].str[:2].astype(int), unit="h")
    return pd.DataFrame({"t": t.astype("datetime64[ns]"), "da": d.Price.astype(float)})


def _fuel(a, b):
    d = pd.DataFrame(_json(f"{ELX}datasets/FUELHH/stream?settlementDateFrom={a:%Y-%m-%d}&settlementDateTo={b:%Y-%m-%d}"))
    if d.empty:
        return None
    d["t"] = _t(d.startTime)
    g = d.drop_duplicates(["t", "fuelType"]).pivot(index="t", columns="fuelType", values="generation").astype(float)
    return pd.DataFrame({"nimp": g[[c for c in g if c.startswith("INT")]].sum(axis=1), "gas": g["CCGT"], "windo": g["WIND"],
                         "dem": g.sum(axis=1)}).reset_index()


def _vintage(name, col, boundary):
    def f(a, b):
        d = pd.DataFrame(_json(f"{ELX}datasets/{name}/stream?publishDateTimeFrom={_z(a)}&publishDateTimeTo={_z(b)}" + ("&boundary=N" if boundary else "")))
        if d.empty:
            return None
        o = pd.DataFrame({"pub": _t(d.publishTime), "t": _t(d.startTime), "v": d[col].astype("float32")})
        lead = o.t - o["pub"]
        return o[(lead >= pd.Timedelta(0)) & (lead <= pd.Timedelta(hours=48))]
    return f


def _solar_id(year):
    """NESO opens each year's archive late (2026's on 31 March), so later years are looked up and the newest known one is the fallback."""
    if year not in SOLAR_ID and year > max(SOLAR_ID):
        r = json.loads(desk.get(NESO_PACKAGE, region="gb"))["result"]["resources"]
        SOLAR_ID[year] = {x["name"]: x["id"] for x in r}.get(f"Embedded Solar and Wind Forecast Archive {year}", SOLAR_ID[max(SOLAR_ID)])
    return SOLAR_ID.get(year)


def solar_now(data_dir):
    """The forecast in force, stamped with the time its file was published. Each new issue is kept: it is the only record until the archive opens."""
    r = [x for x in json.loads(desk.get(NESO_PACKAGE, region="gb"))["result"]["resources"] if x["name"] == "Embedded Solar and Wind Forecast"][0]
    pub = pd.Timestamp(r["last_modified"]).floor("s").as_unit("ns")
    path = f"{data_dir}/solar_issue_{pub:%Y%m%dT%H%M%S}.parquet"
    if not os.path.exists(path):
        d = pd.read_csv(io.BytesIO(desk.get(f"https://api.neso.energy/datastore/dump/{r['id']}", region="gb")))
        t = pd.to_datetime(d.DATE_GMT.str[:10] + " " + d.TIME_GMT.str[:5]) - pd.Timedelta(minutes=30)
        o = pd.DataFrame({"pub": pub, "t": t.astype("datetime64[ns]"), "s": d.EMBEDDED_SOLAR_FORECAST.astype("float32"), "w": d.EMBEDDED_WIND_FORECAST.astype("float32")})
        o[o.t < pub + pd.Timedelta(hours=60)].to_parquet(path)
    return pub


def _solar(a, b):
    if _solar_id(a.year) is None:
        return None
    q = (f'SELECT "DATE_GMT","TIME_GMT","EMBEDDED_WIND_FORECAST" AS w,"EMBEDDED_SOLAR_FORECAST" AS s,"Forecast_Datetime" AS p FROM "{_solar_id(a.year)}" '
         f"WHERE \"Forecast_Datetime\">='{a:%Y-%m-%d}' AND \"Forecast_Datetime\"<='{b:%Y-%m-%d} 23:59' "
         f'AND "DATE_GMT"<"Forecast_Datetime"+INTERVAL \'40 hours\'')
    r = _json(NESO + urllib.parse.quote(q))["result"]["records"]
    assert len(r) < 32000, "row limit"
    if not r:
        return None
    d = pd.DataFrame(r)
    t = pd.to_datetime(d.DATE_GMT.str[:10] + " " + d.TIME_GMT.str[:5]) - pd.Timedelta(minutes=30)      # stamped at the end of the half-hour
    return pd.DataFrame({"pub": pd.to_datetime(d.p, format="ISO8601").astype("datetime64[ns]") + pd.Timedelta(minutes=30),  # 30 min allowed for publication
                         "t": t.astype("datetime64[ns]"), "s": d.s.astype("float32"), "w": d.w.astype("float32")})


SOURCES = {"da": (_da, 31), "mid": (_mid, 31), "sip": (_sip, 1), "fuel": (_fuel, 31), "wind": (_vintage("WINDFOR", "generation", False), 7),
           "ndf": (_vintage("NDF", "demand", True), 3), "imb": (_vintage("IMBALNGC", "imbalance", True), 3), "solar": (_solar, 10)}


def fetch(start, end, data_dir):
    """Dates inclusive. One file per source and month; a file for a part month carries its dates and is overlaid later."""
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    # desk.get does not see dates inside a URL-encoded NESO query, so the lock is repeated here
    if b >= pd.Timestamp(desk.LOCK["gb"]) and not desk._unlocked:
        raise PermissionError("locked period")
    os.makedirs(data_dir, exist_ok=True)
    for name, (f, days) in SOURCES.items():
        m = a
        while m <= b:
            e = min(m + pd.offsets.MonthEnd(0), b)
            path = f"{data_dir}/{name}_{m:%Y%m%d}_{e:%Y%m%d}.parquet"
            if not os.path.exists(path):
                with ThreadPoolExecutor(6 if name != "solar" else 3) as ex:
                    got = [x for x in ex.map(lambda w: f(*w), _windows(m, e, days)) if x is not None and len(x)]
                if got:
                    pd.concat(got, ignore_index=True).to_parquet(path)
                else:
                    print("no data", name, m.date(), e.date())
            m = e + pd.Timedelta(days=1)


# ------------------------------------------------------------------ table
def _load(data_dir, name, end):
    fs = sorted(glob.glob(f"{data_dir}/{name}_*.parquet"))
    d = pd.concat([pd.read_parquet(p) for p in fs], ignore_index=True)
    k = ["pub", "t"] if "pub" in d else ["t"]
    return d.drop_duplicates(k, keep="last").sort_values(k)


def _asof(v, t, cut, col="v"):
    """Latest forecast for each target time published at or before its cut."""
    v = v[["pub", "t", col]].dropna().sort_values("pub")
    q = pd.DataFrame({"t": np.asarray(t, "datetime64[ns]"), "pub": np.asarray(cut, "datetime64[ns]"), "i": np.arange(len(t))}).sort_values("pub")
    return pd.merge_asof(q, v, on="pub", by="t").sort_values("i")[col].to_numpy(float)


def _hourly(v, t, cut, col="v"):
    return (_asof(v, t, cut, col) + _asof(v, t + pd.Timedelta(minutes=30), cut, col)) / 2


def table(data_dir, end):
    end = pd.Timestamp(end)
    idx = pd.date_range(pd.Timestamp(FIRST_DATA), end + pd.Timedelta(hours=23), freq="h")
    L = lambda n: _load(data_dir, n, end)
    H = pd.DataFrame(index=idx)
    h = L("sip").set_index("t").join(L("mid").set_index("t"))
    h.loc[~(h.vol > 0), "mid"] = np.nan
    n = h.resample("h").count()
    h = h.resample("h").mean()
    for c in ("sip", "mid", "niv"):
        H[c] = h[c].where(n[c] == 2).reindex(idx)              # both half-hours needed
    H["da"] = L("da").set_index("t").da.reindex(idx)
    f = L("fuel").set_index("t").resample("h").mean()
    for c in f:
        H[c] = f[c].reindex(idx)
    loc = idx.tz_localize("UTC").tz_convert(UK)
    H["hr"] = loc.hour
    H["dd"] = (loc.tz_localize(None) + pd.Timedelta(hours=1)).normalize()
    H["pos"] = H.groupby("dd").cumcount()
    cutA = (pd.DatetimeIndex(H.dd) - pd.Timedelta(days=1) + pd.Timedelta(hours=9, minutes=15)).tz_localize(UK).tz_convert("UTC").tz_localize(None)
    cutB = idx - pd.Timedelta(minutes=510)                     # before the MID window (8 h 15 min before delivery) opens
    wind, ndf, sol, imb = L("wind"), L("ndf"), L("solar"), L("imb")
    H["wind"], H["ndf"] = _asof(wind, idx, cutA), _hourly(ndf, idx, cutA)
    H["sol"], H["ewind"] = _hourly(sol, idx, cutA, "s"), _hourly(sol, idx, cutA, "w")
    H["windB"], H["ndfB"], H["solB"] = _asof(wind, idx, cutB), _hourly(ndf, idx, cutB), _hourly(sol, idx, cutB, "s")
    H["imbB"] = _hourly(imb, idx, cutB)
    H["imbB4"] = pd.concat([pd.Series(_hourly(imb, idx + pd.Timedelta(hours=k), cutB), idx) for k in (-2, -1, 1, 2)], axis=1).mean(axis=1)
    return H


# ------------------------------------------------------------------ features
def _lag(H, s, k, fn=None):
    """Same hour of the delivery day, k delivery days earlier."""
    mi = pd.MultiIndex.from_arrays([H.dd, H.pos])
    W = pd.Series(np.asarray(s, float), index=mi).unstack()
    W = (W if fn is None else fn(W)).shift(k)
    return W.stack().reindex(mi).to_numpy()


def _morning(H, s):
    """Mean of the eight hours to 08:00 UK on the auction morning, carried to the next delivery day."""
    r = s.rolling(8, min_periods=6).mean().shift(2)
    at = r[H.hr == 9]
    at.index = H.dd[at.index]
    return H.dd.map(at.groupby(level=0).last().shift(1))


def features_a(H):
    """Known by 09:15 UK on the day before delivery, except p (own auction price), which only shapes the order curve."""
    ma = lambda n, m: (lambda W: W.rolling(n, min_periods=m).mean())
    lev = H.dd.map(H.groupby("dd").da.mean().shift(1).rolling(7, min_periods=3).mean()).clip(lower=20)
    dm, ds = (H.mid - H.da), (H.sip - H.da)
    p1, p7 = _lag(H, H.da, 1), _lag(H, H.da, 1, ma(7, 4))
    X = pd.DataFrame(index=H.index)
    X["p"], X["pk_p"] = 0.0, 0.0                                # filled by _with_price
    X["p1"], X["p7"] = (p1 - p7) / lev, p7 / lev
    c2 = lambda s: (s / lev).clip(-2, 2)
    X["dm2"], X["dm14"], X["ds14"] = c2(_lag(H, dm, 2)), c2(_lag(H, dm, 2, ma(14, 7))), c2(_lag(H, ds, 2, ma(14, 7)))
    day = pd.DataFrame({"dm": dm, "ds": ds, "niv": H.niv}).groupby(H.dd).mean().shift(2)
    X["d2dm"], X["d2ds"], X["d2niv"] = c2(H.dd.map(day.dm)), c2(H.dd.map(day.ds)), H.dd.map(day.niv) / 300
    X["odm"], X["ods"], X["oniv"] = c2(_morning(H, dm)), c2(_morning(H, ds)), _morning(H, H.niv) / 300
    for c in ("wind", "ndf", "sol", "ewind"):
        X[c] = H[c] / 1000
        X[c + "_d"] = H[c].groupby(H.dd).transform("mean") / 1000
        X[c + "_1"] = X[c] - _lag(H, H[c], 1) / 1000
    dow = H.dd.dt.dayofweek
    X["we"], X["mon"] = (dow >= 5) * 1.0, (dow == 0) * 1.0
    for b in range(0, 24, 3):
        X[f"h{b}"] = (H.hr // 3 * 3 == b) * 1.0
    res = (H.ndf - H.wind) / 1000
    X["res"], X["res_x"] = res, res.groupby(H.dd).transform("max")
    X["res7"], X["ramp"] = res - _lag(H, res, 1, ma(7, 4)), res - res.shift(3)
    X["nimp2"], X["gas2"] = _lag(H, H.nimp / 1000, 2), _lag(H, H.gas / 1000, 2)
    X["werr"] = _morning(H, (H.wind - H.windo) / 1000)
    run = ((H.dem - H.windo) / 1000).groupby(H.dd).max().rolling(3).max().shift(2)
    X["gap"] = X.res_x - H.dd.map(run)
    doy = H.dd.dt.dayofyear
    X["sin"], X["cos"], X["loglev"] = np.sin(2 * np.pi * doy / 365), np.cos(2 * np.pi * doy / 365), np.log(lev / 80)
    aux = pd.DataFrame({"lev": lev, "p7": p7, "p1": p1, "pk": H.hr.between(16, 20) * 1.0}, index=H.index)
    peak = X.res_x.groupby(H.dd).first()
    aux["tight"] = H.dd.map(peak > peak.rolling(365, min_periods=120).quantile(0.97).shift(1)).astype(bool)
    aux["size"] = (lev / np.fmax(p1, p7)).clip(upper=1).clip(lower=0).where(np.fmax(p1, p7) > 0, 1.0)
    return X, aux


def _with_price(X, aux, price):
    X = X.copy()
    X["p"] = (price - aux.p7) / aux.lev
    X["pk_p"] = X.p * aux.pk
    return X


def features_b(H):
    """Known 8.5 h before the hour starts; outcomes only from hours that ended at least 90 minutes before that."""
    k = 11                                                      # hour starting 11 h earlier ends 10 h earlier
    ms, lev = H.sip - H.mid, H.da.rolling(168, min_periods=72).mean().shift(k).clip(lower=20)
    c1 = lambda s: (s / lev).clip(-1, 1)
    X = pd.DataFrame(index=H.index)
    for j in (0, 1):
        X[f"niv{j}"] = H.niv.shift(k + j) / 300
    X["niv4"], X["niv24"] = H.niv.shift(k).rolling(4).mean() / 300, H.niv.shift(k).rolling(24).mean() / 300
    X["ms4"], X["ms24"] = c1(ms.shift(k).rolling(4).mean()), c1(ms.shift(k).rolling(24).mean())
    X["ms14"] = c1(pd.Series(_lag(H, ms, 2, lambda W: W.rolling(14, min_periods=7).mean()), H.index))
    X["dalev"] = (H.da / lev).clip(-2, 4)
    X["md4"] = c1((H.mid - H.da).shift(k).rolling(4).mean())
    X["wind"], X["wrev"] = H.windB / 1e4, (H.windB - H.wind) / 1e3
    e = (H.windo - H.windB).shift(k) / 1e3
    X["werr"], X["werr4"] = e, e.rolling(4, min_periods=1).mean()
    X["ndf"], X["sol"], X["srev"] = H.ndfB / 1e4, H.solB / 1e3, (H.solB - H.sol) / 1e3
    X["imb"], X["imb4"] = H.imbB / 1e3, H.imbB4 / 1e3
    X["nimp"] = H.nimp.shift(k) / 1e3
    efa = ((H.hr + 1) % 24) // 4
    for b in range(6):
        X[f"e{b}"] = (efa == b) * 1.0                           # four-hour blocks only: no within-block shape is learnt from the clock
    X["we"] = (H.dd.dt.dayofweek >= 5) * 1.0
    return X, lev


# ------------------------------------------------------------------ models, refitted on the first of each month
class _Ridge:
    def fit(self, X, y, lam=50):
        A = X.to_numpy(float)
        self.mu, self.sd = A.mean(0), A.std(0) + 1e-9
        A = np.c_[(A - self.mu) / self.sd, np.ones(len(A))]
        R = lam * np.eye(A.shape[1]) * len(y) / 1000
        R[-1, -1] = 0
        self.b = np.linalg.solve(A.T @ A + R, A.T @ y)
        return self

    def predict(self, X):
        return ((X.to_numpy(float) - self.mu) / self.sd) @ self.b[:-1] + self.b[-1]


def _gbm(X, y, seeds=3):
    import lightgbm as lgb
    mono = [-1 if c in ("p", "pk_p") else 0 for c in X.columns]
    return [lgb.LGBMRegressor(n_estimators=150, learning_rate=0.03, num_leaves=8, min_child_samples=300, subsample=0.5, subsample_freq=1,
                              colsample_bytree=0.4, reg_lambda=20, n_jobs=1, verbose=-1, random_state=s, monotone_constraints=mono).fit(X, y) for s in range(seeds)]


GRID = np.r_[-3, np.arange(-1.5, 1.5, 0.05), 1.5, 2, 3, 5]       # own price relative to the 7-day mean of that hour, in units of the price level


def orders(H, start, end, gbm=True, th=TH_A, tight_rule=True):
    """Auction orders per hour: buy `size` MW at or below p_buy, sell `size` MW at or above p_sell."""
    X, aux = features_a(H)
    Xp = _with_price(X, aux, H.da)
    y = {"sip": (H.sip - H.da) / aux.lev, "bl": ((H.sip + H.mid) / 2 - H.da) / aux.lev}
    known = X.drop(columns=["p", "pk_p"]).notna().all(axis=1) & aux[["lev", "p7"]].notna().all(axis=1)
    out = []
    for m in pd.date_range(pd.Timestamp(start).replace(day=1), end, freq="MS"):
        tr = known & y["bl"].notna() & (H.dd < m - pd.Timedelta(days=2)) & (H.dd >= m - pd.Timedelta(days=1500))
        te = known & (H.dd >= max(m, pd.Timestamp(start))) & (H.dd < m + pd.offsets.MonthBegin(1)) & (H.dd <= pd.Timestamp(end))
        if not te.any():
            continue
        R = [_Ridge().fit(Xp[tr], y[k][tr].clip(-1, 1).to_numpy()) for k in ("sip", "bl")]
        G = _gbm(Xp[tr], y["bl"][tr].clip(-1, 1).to_numpy()) if gbm else []
        Xt, at = X[te], aux[te]
        P = np.empty((te.sum(), len(GRID)))
        for j, g in enumerate(GRID):
            Z = Xt.copy()
            Z["p"], Z["pk_p"] = g, g * at.pk
            r = np.mean([k.predict(Z) for k in R], axis=0)
            P[:, j] = (r + np.mean([k.predict(Z) for k in G], axis=0)) / 2 if G else r
        P *= at.lev.to_numpy()[:, None]                          # expected cash-out minus auction price at each clearing price, pounds
        buy = np.minimum.accumulate(P, axis=1) > th              # holds at this price and at every lower one
        sell = np.minimum.accumulate(-P[:, ::-1], axis=1)[:, ::-1] > th
        nb, ns = buy.sum(1), sell.sum(1)
        price = lambda j: at.p7.to_numpy() + GRID[np.clip(j, 0, len(GRID) - 1)] * at.lev.to_numpy()
        o = pd.DataFrame({"dd": H.dd[te], "size": at["size"].round(2), "p_buy": np.where(nb > 0, price(nb - 1), np.nan),
                          "p_sell": np.where(ns > 0, price(len(GRID) - ns), np.nan)}, index=Xt.index)
        if tight_rule:
            o.loc[at.tight, "p_sell"] = np.nan                   # no sales into a day forecast to be among the tightest 3% of the past year
        out.append(o)
    return pd.concat(out)


def revisions(H, start, end, th=TH_B):
    """MW bought (+) or sold (-) in the last eight hours before each hour, fixed 8.5 h ahead."""
    X, lev = features_b(H)
    y, ok = (H.sip - H.mid) / lev, X.notna().all(axis=1) & lev.notna()
    q = pd.Series(np.nan, index=H.index)
    for m in pd.date_range(pd.Timestamp(start).replace(day=1), end, freq="MS"):
        tr = ok & y.notna() & (H.dd < m - pd.Timedelta(days=2)) & (H.dd >= m - pd.Timedelta(days=730))
        te = ok & (H.dd >= max(m, pd.Timestamp(start))) & (H.dd < m + pd.offsets.MonthBegin(1)) & (H.dd <= pd.Timestamp(end))
        if te.any():
            q[te] = _Ridge().fit(X[tr], y[tr].clip(-1, 1).to_numpy()).predict(X[te])
    e = q * lev
    size = (lev / H.da.clip(lower=1)).clip(upper=1)              # the auction price is known by then
    return (np.sign(e) * (e.abs() > th) * size).round(2).fillna(0.0)


def positions(data_dir, start, end, H=None):
    H = table(data_dir, end) if H is None else H
    o = orders(H, start, end)
    b = W_B * revisions(H, start, end)
    return {"auction_cashout": o, "auction_cashout_plus": o.assign(revision=b.reindex(o.index))}


def _fills(H, o):
    da = H.da.reindex(o.index)
    return (o["size"] * ((da <= o.p_buy) * 1.0 - (da >= o.p_sell) * 1.0)).where(da.notna(), 0.0)


def run(data_dir, start, end):
    H = table(data_dir, end)
    P = positions(data_dir, start, end, H)
    o = P["auction_cashout_plus"]
    G = H.reindex(o.index)
    ok = G.sip.notna()
    a = _fills(H, o).where(ok, 0.0)
    b = o.revision.where(ok & G.mid.notna(), 0.0).fillna(0.0)
    days = pd.date_range(start, end)
    daily = lambda g, c, m: pd.DataFrame({"gross": g, "cost": c, "mwh": m}).groupby(o.dd).sum().reindex(days, fill_value=0.0)
    ga, gb = (a * (G.sip - G.da)).fillna(0.0), (b * (G.sip - G.mid)).fillna(0.0)
    return {"auction_cashout": daily(ga, C_DA * a.abs(), a.abs()),
            "auction_cashout_plus": daily(ga + gb, C_DA * a.abs() + C_MID * b.abs(), a.abs() + b.abs())}


if __name__ == "__main__":
    d, s, e = sys.argv[2:5]
    if sys.argv[1] == "fetch":
        fetch(s, e, d)
    else:
        for k, v in run(d, s, e).items():
            print(k, desk.score(v, start=s, end=e))
