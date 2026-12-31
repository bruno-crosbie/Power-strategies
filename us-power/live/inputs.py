"""Downloads and model inputs for the California paper trade.

Everything here is known before the California day-ahead market closes at 10:00 Pacific on the day before delivery:
the 06:00 UTC NOAA forecast of that morning, day-ahead prices to the day before delivery, and real-time prices and
demand to two days before.
"""
import io
import json
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import eccodes as ec
import lightgbm as lgb
import numpy as np
import pandas as pd
import requests
from pandas.tseries.holiday import USFederalHolidayCalendar

HERE = Path(__file__).resolve().parent
MODELS = HERE / "models"
DAY = pd.Timedelta(days=1)
HUBS = {"TH_SP15_GEN-APND": "SP-15", "TH_NP15_GEN-APND": "NP-15"}
BLOCKS = [(0, 7), (7, 12), (12, 17), (17, 22)]
MIN_HOURS = np.array([5, 4, 4, 4])

OASIS = "https://oasis.caiso.com/oasisapi/SingleZip"
EIA = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_{}.csv"
HENRY_HUB = "https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls"
GFS = "https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{:%Y%m%d}/06/atmos/gfs.t06z.pgrb2.1p00.f{:03d}"


class NotReady(Exception):
    """An input is not published yet. The next scheduled attempt can still succeed."""


# ---------------------------------------------------------------- prices

def fetch_prices(start, end):
    """Hourly day-ahead and real-time (15-minute market) prices for whole Pacific days from start up to, not including, end."""
    queries = {"da": ("PRC_LMP", "12", "DAM"), "rt": ("PRC_RTPD_LMP", "3", "RTPD")}
    utc = lambda t: t.tz_localize("America/Los_Angeles").tz_convert("UTC").strftime("%Y%m%dT%H:%M-0000")
    parts = []
    while start < end:
        stop = min(start + 28 * DAY, end)
        for kind, (name, version, run) in queries.items():
            for attempt in range(5):
                time.sleep(6)    # the operator limits automated requests to one every five seconds
                r = requests.get(OASIS, timeout=120, params=dict(
                    resultformat=6, queryname=name, version=version, market_run_id=run, node=",".join(HUBS),
                    startdatetime=utc(start), enddatetime=utc(stop)))
                if not r.ok or r.content[:2] != b"PK":
                    print(f"{kind} {start.date()}: status {r.status_code}, attempt {attempt + 1}")
                    time.sleep(10)
                    continue
                z = zipfile.ZipFile(io.BytesIO(r.content))
                if z.namelist()[0].endswith("csv"):
                    x = pd.read_csv(z.open(z.namelist()[0]))
                    x = x[x.LMP_TYPE == "LMP"]
                    value = next(c for c in ("MW", "PRC", "VALUE") if c in x)
                    parts.append(pd.DataFrame({"kind": kind, "ts": x.INTERVALSTARTTIME_GMT, "hub": x.NODE.map(HUBS), "p": x[value]}))
                else:
                    print(f"{kind} {start.date()}: no data published")
                break
            else:
                raise NotReady(f"{kind} prices from {start.date()} could not be downloaded")
        start = stop
    if not parts:
        return pd.DataFrame(columns=["date", "h", "hub", "da", "rt"])
    x = pd.concat(parts)
    t = pd.to_datetime(x.ts, utc=True).dt.tz_convert("America/Los_Angeles")
    x["date"], x["h"] = t.dt.tz_localize(None).dt.normalize(), t.dt.hour
    x["n"] = 1
    g = x.groupby(["date", "h", "hub", "kind"]).agg(p=("p", "mean"), n=("n", "sum"))
    g = g[(g.index.get_level_values("kind") == "da") | (g.n >= 4)]    # an hour counts once all four quarters are in
    return g.p.unstack().reindex(columns=["da", "rt"]).round(4).reset_index()


def merge(old, new, keys):
    """New rows win, except that a missing new value never replaces a stored one."""
    if not len(new):
        return old
    return new.set_index(keys).combine_first(old.set_index(keys)).sort_index().reset_index()[list(old.columns)]


def days_with(prices, column, hours=23):
    """Days where every hub has the column for a full day (23 hours when clocks go forward)."""
    n = prices.dropna(subset=[column]).groupby(["date", "hub"]).size().unstack()
    return set(n.index[(n.reindex(columns=list(HUBS.values())) >= hours).all(axis=1)])


# ---------------------------------------------------------------- demand, wind and solar

def fetch_demand(day):
    """Hourly California demand, wind and solar from the EIA grid monitor for the half-year of the day given."""
    half = f"{day.year}_{'Jan_Jun' if day.month < 7 else 'Jul_Dec'}"
    r = requests.get(EIA.format(half), timeout=300)
    if r.status_code == 404 or "html" in r.headers.get("Content-Type", ""):    # EIA answers a missing file with a web page
        raise NotReady(f"no EIA file for {half}")
    r.raise_for_status()
    d = pd.read_csv(io.BytesIO(r.content), low_memory=False, thousands=",")
    d = d[d["Balancing Authority"] == "CISO"]

    def generation(fuel):
        for c in (f"Net Generation (MW) from {fuel} (Adjusted)", f"Net Generation (MW) from {fuel}"):
            if c in d and d[c].notna().mean() > .1:
                return d[c]
        return d[[c for c in d if f"from {fuel} " in c and "Adjusted" in c]].sum(axis=1, min_count=1)

    e = pd.DataFrame({"date": pd.to_datetime(d["Data Date"]), "h": d["Hour Number"].astype(int) - 1,
                      "demand": d["Demand (MW) (Adjusted)"], "dfc": d["Demand Forecast (MW)"],
                      "wind": generation("Wind"), "solar": generation("Solar")})
    for c in e.columns[2:]:
        e[c] = pd.to_numeric(e[c], errors="coerce")
    return e.groupby(["date", "h"]).mean().reset_index()


def henry_hub():
    """Daily gas price. Used as a model input only and never saved here, because reuse rights are uncertain."""
    r = requests.get(HENRY_HUB, timeout=120)
    r.raise_for_status()
    x = pd.read_excel(io.BytesIO(r.content), sheet_name="Data 1", skiprows=2)
    x.columns = ["d", "p"]
    return x.dropna().set_index("d").p


# ---------------------------------------------------------------- weather

LAT, LON = np.arange(50, 23, -1), np.arange(-126, -65)
STEPS, LATER = [24, 27, 30, 33, 36, 39, 42, 45, 48, 51], [48, 54, 60, 66, 72]
FIELDS = {"t": "TMP:2 m above ground", "d": "DPT:2 m above ground", "u": "UGRD:80 m above ground",
          "v": "VGRD:80 m above ground", "s": "DSWRF:surface"}
CITIES = [(34.05, -118.2, 4), (37.8, -122.2, 2), (32.8, -117, 1.5), (38.6, -121.5, 1), (33.9, -117.3, 1.5), (36.7, -119.8, 1)]
WIND = [(35, -118.4), (37.7, -121.6), (33.9, -116.6)]
SOLAR = [(35.3, -119), (33.5, -115.5), (35, -117.3), (36.5, -120.2)]


def _get(url, span=None):
    for attempt in range(4):
        try:
            r = requests.get(url, headers={"Range": f"bytes={span}"} if span else {}, timeout=30)
            if r.status_code in (403, 404):
                return None
            if r.ok:
                return r.content
        except requests.RequestException:
            pass
        time.sleep(.5 * 2 ** attempt)
    return None


def _step(job):
    run, hour, fields = job
    url = GFS.format(run, hour)
    index = _get(url + ".idx")
    if not index:
        raise NotReady(f"NOAA forecast {run:%Y-%m-%d} 06:00 UTC, hour {hour}, not published")
    lines, out = index.decode().splitlines(), {}
    for k in fields:
        n = next((j for j, l in enumerate(lines) if FIELDS[k] in l and (k != "s" or "ave" in l)), None)
        if n is None:
            raise NotReady(f"{FIELDS[k]} missing from forecast hour {hour}")
        end = int(lines[n + 1].split(":")[1]) - 1 if n + 1 < len(lines) else ""
        raw = _get(url, f"{int(lines[n].split(':')[1])}-{end}")
        if not raw:
            raise NotReady(f"{FIELDS[k]} could not be read for forecast hour {hour}")
        handle = ec.codes_new_from_message(raw)
        grid = ec.codes_get_values(handle).reshape(181, 360)
        ec.codes_release(handle)
        out[k] = grid[90 - LAT][:, LON % 360].astype("float32")
    return run, hour, out


def _at(a, lat, lon):
    y, x = 50 - lat, lon + 126
    i, j = min(int(y), 25), min(int(x), 59)
    u, v = y - i, x - j
    return a[..., i, j] * (1 - u) * (1 - v) + a[..., i + 1, j] * u * (1 - v) + a[..., i, j + 1] * (1 - u) * v + a[..., i + 1, j + 1] * u * v


def weather(day):
    """Weather inputs for four blocks of the delivery day, from the forecast issued the morning before."""
    run, before = day - DAY, day - 2 * DAY
    jobs = [(run, h, "tduvs") for h in STEPS] + [(before, h, "tuv") for h in LATER]
    with ThreadPoolExecutor(12) as x:
        got = {(r, h): o for r, h, o in x.map(_step, jobs)}
    now = {k: np.stack([got[run, h][k] for h in STEPS]) for k in FIELDS}
    old = {k: np.stack([got[before, h][k] for h in LATER]) for k in "tuv"}
    weight = np.array([c[2] for c in CITIES]) / sum(c[2] for c in CITIES)

    def mean(a, points, w=None):
        return np.average(np.stack([_at(a, *p[:2]) for p in points], -1), axis=-1, weights=w)

    def output(speed):
        x = np.clip((np.stack([_at(speed, *p) for p in WIND], -1) - 3) / 9, 0, 1)
        return (x ** 2 * (3 - 2 * x)).mean(-1)

    t, d = now["t"] - 273.15, now["d"] - 273.15
    temp, dew = mean(t, CITIES, weight), mean(d, CITIES, weight)
    heat, cool = mean(np.maximum(18 - t, 0), CITIES, weight), mean(np.maximum(t - 20, 0), CITIES, weight)
    sun, wind = mean(now["s"], SOLAR), output(np.hypot(now["u"], now["v"]))
    temp0, wind0 = mean(old["t"] - 273.15, CITIES, weight), output(np.hypot(old["u"], old["v"]))
    offset = 8 - (day.tz_localize("America/New_York").dst().seconds > 0)
    rows = []
    for b, (first, last) in enumerate(BLOCKS):
        q = np.linspace(18 + offset + first, 18 + offset + last, 6)
        f, f0 = (lambda v: np.interp(q, STEPS, v)), (lambda v: np.interp(q + 24, LATER, v))
        # radiation is published as means over six-hour windows
        sr = np.mean([next((sun[STEPS.index(u)] for u in (24, 30, 36, 42, 48) if u - 6 < h <= u), 0.) for h in q])
        rows.append(dict(b=b, t=f(temp).mean(), tx=f(temp).max(), tn=f(temp).min(), dp=f(dew).mean(), hdd=f(heat).mean(),
                         cdd=f(cool).mean(), ws=f(wind).mean(), sr=sr, dT=f(temp).mean() - f0(temp0).mean(),
                         dW=f(wind).mean() - f0(wind0).mean(), tday=temp.mean()))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- model inputs

def fundamentals(day, demand, wx, gas):
    """Demand, wind and solar forecasts for the four blocks, scaled as in training."""
    e = demand[demand.date <= day - 2 * DAY].set_index(["date", "h"])
    e = e.where(e.abs() < 3e5)
    e.loc[(e.demand <= 0) | (e.dfc <= 0) | ((e.dfc / e.demand - 1).abs() > .3), ["demand", "dfc"]] = np.nan
    hour = e.index.get_level_values("h")
    x = e.assign(b=np.select([hour < 7, hour < 12, hour < 17, hour < 22], [0, 1, 2, 3], -1))
    x = x[x.b >= 0]
    g = x.groupby([x.index.get_level_values("date"), "b"])
    v, n = g.mean(), g.size()
    v = v[n.values >= MIN_HOURS[v.index.get_level_values("b")]].unstack("b")
    v = v.reindex(pd.date_range(v.index.min(), day))
    lag = lambda c, k: v[c].shift(k).loc[day]
    recent = lambda c: v[c].shift(2).rolling(7, min_periods=4).mean().loc[day]
    peak = v.demand.max(axis=1).shift(2).rolling(365, min_periods=60).max().loc[day]
    cap_w = v.wind.shift(2).rolling(120, min_periods=20).quantile(.95).loc[day]
    cap_s = v.solar.shift(2).rolling(45, min_periods=10).quantile(.95).loc[day]
    d = wx.set_index("b", drop=False)
    d.index.name = None
    d["dow"], d["doy"] = day.dayofweek, day.dayofyear
    d["hol"] = int(day in USFederalHolidayCalendar().holidays(day - 10 * DAY, day + 10 * DAY))
    m7 = recent("demand")
    d["demand_l2r"], d["demand_l7r"] = lag("demand", 2) - m7, lag("demand", 7) - m7
    d["wind_l2r"], d["solar_l2r"] = lag("wind", 2) / cap_w, lag("solar", 2) / cap_s
    names = json.loads((MODELS / "stage1.json").read_text())
    f = {k: lgb.Booster(model_file=str(MODELS / f"{k}.txt")).predict(d[c]) for k, c in names.items()}
    load, wind = f["load"] + m7, f["wind"] * cap_w
    solar = (f["solar"] * cap_s).where(cap_s > 20, 0)
    d["nl_r"] = (load - wind - solar) / peak
    d["nl_d"] = d.nl_r - (m7 - recent("wind") - recent("solar")) / peak
    d["w_r"], d["w_d"], d["s_d"] = wind / cap_w, (wind - recent("wind")) / peak, (solar - recent("solar")) / peak
    d["hh"] = gas[gas.index <= day - 3 * DAY].iloc[-1]
    return d.reset_index(drop=True)


def price_history(day, prices):
    """Hourly inputs from past prices for each hub. Day-ahead prices to the day before, real-time to two days before."""
    out = []
    for hub, g in prices[prices.date < day].groupby("hub"):
        table = lambda c: g.pivot_table(index="date", columns="h", values=c).reindex(
            index=pd.date_range(day - 400 * DAY, day), columns=range(24))
        a, r = table("da"), table("rt")
        s = a - r
        smooth = lambda x: (x + x.shift(1, axis=1).fillna(x) + x.shift(-1, axis=1).fillna(x)) / 3
        mean = lambda x, w, n, k: smooth(x.shift(k).rolling(w, min_periods=n).mean()).loc[day]
        scale = s.abs().mean(axis=1).shift(2).rolling(60, min_periods=30).mean().loc[day] + 1
        d = pd.DataFrame({
            "a28": mean(a, 28, 14, 1), "a7": mean(a, 7, 4, 1), "a1": a.shift(1).loc[day], "a7d": a.shift(7).loc[day],
            "r7": mean(r, 7, 4, 2), "r28": mean(r, 28, 14, 2), "r2": smooth(r.shift(2)).loc[day],
            "s7": mean(s, 7, 4, 2), "s28": mean(s, 28, 14, 2), "s90": mean(s, 90, 45, 2), "s365": mean(s, 365, 150, 2),
            "vh": smooth(s.shift(2).pow(2).rolling(60, min_periods=30).mean()).loc[day] ** .5})
        d["sday"] = s.mean(axis=1).shift(2).rolling(28, min_periods=14).mean().loc[day]
        d["sc"], d["hub"], d["h"] = scale, hub, range(24)
        out.append(d)
    d = pd.concat(out, ignore_index=True)
    for c in ("s7", "s28", "s90", "s365", "sday", "vh"):
        d["z_" + c] = d[c] / d.sc
    for c in ("a1", "a7", "a28", "r7", "r28"):
        d["l_" + c] = d[c] / d.sc
    d["l_a1a28"] = (d.a1 - d.a28) / d.sc
    d["rt_da"], d["dow"], d["mon"], d["mk"] = d.sc / (d.a28.abs() + 5), day.dayofweek, day.month, 0
    d["b"] = np.select([d.h < 7, d.h < 12, d.h < 17, d.h < 22], [0, 1, 2, 3], 3)
    return d


def with_auction_price(d, da):
    """Adds the inputs that depend on the day-ahead price."""
    d = d.assign(da=da)
    for c in ("a28", "a7", "a1", "a7d", "r7", "r28", "r2"):
        d["x_" + c] = (d.da - d[c]) / d.sc
    d["lev"] = d.da / d.sc
    return d
