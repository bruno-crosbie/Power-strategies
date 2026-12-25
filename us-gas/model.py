"""US gas storage model: weather inputs, weekly features and the Kalman filter.

Weekly change in Lower 48 working gas is modelled as a seasonal pattern plus weather terms. The base level and the
weather sensitivities follow random walks, so they adjust each week when the reported change is known.
"""
import io
import math

import numpy as np
import pandas as pd
import requests

BASE_F65 = 18.333          # 65F in Celsius, the usual US degree-day base
Q_WEATHER, Q_LEVEL, R = 1.0, 10.0, 15.0 ** 2      # chosen on 2016-2019 reports only
START = pd.Timestamp("2010-01-15")
WINTER = (11, 12, 1, 2, 3)

# city: station, latitude, longitude, population weight (millions, nearest large market)
CITIES = {
    "NewYork": ("USW00014732", 40.78, -73.88, 20.1), "Chicago": ("USW00094846", 41.96, -87.93, 9.6),
    "Dallas": ("USW00003927", 32.90, -97.02, 7.6), "Houston": ("USW00012960", 29.98, -95.36, 7.1),
    "Philadelphia": ("USW00013739", 39.87, -75.23, 6.2), "Washington": ("USW00013743", 38.85, -77.03, 6.4),
    "Atlanta": ("USW00013874", 33.63, -84.44, 6.1), "Boston": ("USW00014739", 42.36, -71.01, 4.9),
    "Detroit": ("USW00094847", 42.23, -83.33, 4.4), "Minneapolis": ("USW00014922", 44.88, -93.23, 3.7),
    "Denver": ("USW00003017", 39.83, -104.66, 3.0), "StLouis": ("USW00013994", 38.75, -90.37, 2.8),
    "LosAngeles": ("USW00023174", 33.94, -118.39, 13.2), "Seattle": ("USW00024233", 47.44, -122.31, 4.0),
    "Phoenix": ("USW00023183", 33.43, -112.00, 4.8),
}
WEIGHTS = pd.Series({c: v[3] for c, v in CITIES.items()})
GFS = "https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{d}/00/atmos/gfs.t00z.pgrb2.1p00.f{h:03d}"
GHCN = "https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/{s}.csv"


def degree_days(temps):
    """Population-weighted heating and cooling degree days from daily city temperatures (C). Missing cities are skipped."""
    ok = temps.notna()
    weight = (ok * WEIGHTS).sum(axis=1).where(ok.sum(axis=1) >= 12)      # at least 12 of 15 cities
    hdd = ((BASE_F65 - temps).clip(lower=0).fillna(0) * WEIGHTS).sum(axis=1) / weight
    cdd = ((temps - BASE_F65).clip(lower=0).fillna(0) * WEIGHTS).sum(axis=1) / weight
    return pd.DataFrame({"hdd": hdd, "cdd": cdd})


# ---------- weather ----------
def gfs_temps(day, lead, session=requests):
    """2 m temperature (C) at each city from the 00Z GFS run of `day`. None if the run is not published."""
    import eccodes
    url = GFS.format(d=pd.Timestamp(day).strftime("%Y%m%d"), h=lead)
    r = session.get(url + ".idx", timeout=60)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    lines = r.text.splitlines()
    i = next(n for n, line in enumerate(lines) if ":TMP:2 m above ground:" in line)
    lo, hi = int(lines[i].split(":")[1]), int(lines[i + 1].split(":")[1]) - 1
    g = session.get(url, headers={"Range": f"bytes={lo}-{hi}"}, timeout=60)
    g.raise_for_status()
    msg = eccodes.codes_new_from_message(g.content)
    try:
        grid = eccodes.codes_get_values(msg).reshape(181, 360) - 273.15       # 90N to 90S, 0E to 359E
    finally:
        eccodes.codes_release(msg)
    out = {}
    for city, (_, lat, lon, _w) in CITIES.items():
        y, x = 90 - lat, lon % 360
        j, k = int(y), int(x)
        fy, fx = y - j, x - k
        k1 = (k + 1) % 360
        out[city] = float((1 - fy) * ((1 - fx) * grid[j, k] + fx * grid[j, k1])
                          + fy * ((1 - fx) * grid[j + 1, k] + fx * grid[j + 1, k1]))
    return out


def gfs_day(day, session=requests):
    """Raw GFS daily mean: average of the 12 h and 24 h forecasts from the 00Z run of the same day."""
    a, b = gfs_temps(day, 12, session), gfs_temps(day, 24, session)
    return None if a is None or b is None else pd.Series({c: (a[c] + b[c]) / 2 for c in CITIES})


def station_temps(since, session=requests):
    """Observed daily mean, (max + min) / 2, from the NOAA station archive. Runs about two weeks behind."""
    out = {}
    for city, (sid, *_rest) in CITIES.items():
        r = session.get(GHCN.format(s=sid), timeout=180)
        r.raise_for_status()
        d = pd.read_csv(io.StringIO(r.text), dtype=str, usecols=["DATE", "ELEMENT", "DATA_VALUE", "Q_FLAG"])
        d = d[d.ELEMENT.isin(["TMAX", "TMIN"]) & d.Q_FLAG.isna() & (d.DATE >= pd.Timestamp(since).strftime("%Y%m%d"))]
        p = d.assign(v=d.DATA_VALUE.astype(float)).pivot_table(index="DATE", columns="ELEMENT", values="v")
        p = p.reindex(columns=["TMAX", "TMIN"])
        s = (p.TMAX + p.TMIN) / 20
        s.index = pd.to_datetime(s.index)
        out[city] = s
    return pd.DataFrame(out).sort_index()


# ---------- model ----------
def week_sum(series, friday):
    """Sum over the seven gas days before the Friday morning reading (Friday to Thursday). NaN if a day is missing."""
    return series.reindex(pd.date_range(friday - pd.Timedelta(days=7), periods=7)).sum(min_count=7)


def features(friday, hdd, cdd):
    t = 2 * math.pi * (friday - pd.Timestamp("2010-01-01")).days / 365.25
    return np.array([1, math.sin(t), math.cos(t), math.sin(2 * t), math.cos(2 * t), hdd / 50, (hdd / 50) ** 2, cdd / 20])


def run_filter(storage, daily):
    """Runs the filter over every report. Returns the coefficients after the last report and the one-week-ahead errors."""
    weeks = storage.index[storage.index >= START]
    change = storage.diff()
    n = 8
    b, p = np.zeros(n), np.eye(n) * 1e4
    q = np.zeros(n)
    q[0], q[5], q[7] = Q_LEVEL, Q_WEATHER, Q_WEATHER
    err = {}
    for k in weeks:
        a = features(k, week_sum(daily.hdd, k), week_sum(daily.cdd, k))
        if not np.isfinite(a).all():
            raise ValueError(f"weather missing for week ending {k.date()}")
        p = p + np.diag(q)
        miss = change[k] - a @ b
        gain = p @ a / (a @ p @ a + R)
        b = b + gain * miss
        p = p - np.outer(gain, a @ p)
        err[k] = miss
    return b, pd.Series(err)


def half_width(errors, friday):
    """Half-width of the 80% range: the 0.8 quantile of the last 60 absolute errors in the same season, from 2018."""
    e = errors["2018":].abs()
    same = e.index.month.isin(WINTER) == (friday.month in WINTER)
    return float(np.quantile(e[same].iloc[-60:], 0.8))


def five_year_average(storage, friday):
    """Mean change over the same calendar week in the previous five years, interpolated to daily values as EIA does."""
    daily = storage.resample("D").interpolate()
    out = []
    for j in range(1, 6):
        d = friday - pd.DateOffset(years=j)
        out.append(daily[d] - daily[d - pd.Timedelta(days=7)])
    return float(np.mean(out))
