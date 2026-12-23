"""What was public about each future delivery day at every quoting time of the terminal.

Clock: every hour from 07:00 to 17:00 UK time, every day. One row per clock and delivery day, 1 to 20 days ahead.

Timing rules
  N2EX day-ahead price of day D      known from 11:00 UK on D-1 (auction 09:50); day D is quoted until 09:00 on D-1.
                                     Day D runs from 23:00 on D-1 to 23:00 on D, as in the auction
  within-day and imbalance prices    30 min after the half-hour ends
  every forecast                     latest vintage with publish time at or before the clock

Sources: NESO data portal (N2EX hourly prices); Elexon Insights API: MID, system prices, WINDFOR (wind, 66 h ahead), NDFD
(peak demand, 2-14 days), OCNMFD (spare margin, 2-14 days), FOU2T14D (plant availability by fuel, 2-14 days).

  python v2/state.py history DATA_DIR    full history -> v2/data/state.parquet (DATA_DIR: output of remit/src/pull_*.py)
"""
from __future__ import annotations

import io
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT.parent))
import dataset as v1  # noqa: E402

DATA, TZ, UTC = ROOT / "data", "Europe/London", "datetime64[ns, UTC]"
HOURS, AHEAD = range(7, 18), 20
START = pd.Timestamp("2021-06-01")
N2EX = "https://api.neso.energy/datastore/dump/4f27eea5-7038-4f73-9740-e3e4ad47c26a"
API = "https://data.elexon.co.uk/bmrs/api/v1/datasets/"
PLANT = {"NUCLEAR": "nuclear", "CCGT": "gas"}
DAILY = {"NDFD": "demand", "OCNMFD": "surplus", "FOU2T14D": "outputUsable"}
_s = requests.Session()


# ------------------------------------------------------------------ download
def _get(url, params=None):
    for k in range(6):
        try:
            r = _s.get(url, params=params, timeout=90)
            if r.status_code == 200: return r
        except requests.RequestException: pass
        time.sleep(2 * (k + 1))
    raise RuntimeError(f"download failed: {url} {params}")


def pull_daily(name, a, b):
    """All vintages of a 2-14 day forecast published on the days a..b."""
    def one(d):
        x = pd.DataFrame(_get(API + name, {"publishDateTimeFrom": f"{d:%Y-%m-%d}T00:00Z", "publishDateTimeTo": f"{d + pd.Timedelta(days=1):%Y-%m-%d}T00:00Z"}).json()["data"])
        if name == "FOU2T14D" and len(x): x = x[x.fuelType.isin(PLANT) | x.fuelType.str.startswith("INT")]
        return x
    with ThreadPoolExecutor(8) as ex: x = pd.concat(ex.map(one, pd.date_range(a, b)), ignore_index=True)
    return tidy(name, x)


def tidy(name, x):
    out = pd.DataFrame({"publish": pd.to_datetime(x.publishTime, utc=True).astype(UTC), "day": pd.to_datetime(x.forecastDate).astype("datetime64[ns]"), "value": x[DAILY[name]].astype(float) / 1000})
    if name == "FOU2T14D":
        out["fuel"] = x.fuelType.map(PLANT).fillna("links"); out["unit"] = x.fuelType
        out = out.drop_duplicates(["publish", "day", "unit"], keep="last").groupby(["fuel", "publish", "day"], as_index=False).value.sum()
    return out.drop_duplicates([c for c in out if c != "value"], keep="last")


def pull_n2ex():
    d = pd.read_csv(io.StringIO(_get(N2EX).text)); t = pd.to_datetime(d.Date + " " + d["Delivery Period"].str[:5], utc=True)
    s = pd.Series(pd.to_numeric(d.Price, errors="coerce").to_numpy(), index=pd.DatetimeIndex(t).astype(UTC)).sort_index()
    return s[~s.index.duplicated(keep="last")].dropna()


# ------------------------------------------------------------------ daily settlement prices
def delivery(t: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Delivery day of UK local times: the hour from 23:00 belongs to the next day."""
    return (t.tz_localize(None) + pd.Timedelta(hours=1)).normalize()


def daily_prices(n2ex: pd.Series) -> pd.DataFrame:
    """Base (23:00 to 23:00) and peak (07:00-19:00) average per delivery day; incomplete days are missing. The auction covers 23:00-23:00 UK."""
    x = n2ex.tz_convert(TZ); day = delivery(x.index); h = x.index.hour
    need = pd.Series(1, index=pd.date_range(day.min() - pd.Timedelta(days=1), day.max() + pd.Timedelta(days=1), freq="h", tz=TZ)); need = need.groupby(delivery(need.index)).sum()
    g = x.groupby(day); base = g.mean().where(g.size() == need.reindex(g.size().index)); k = (h >= 7) & (h < 19)
    p = x[k].groupby(day[k]); return pd.DataFrame({"base": base, "peak": p.mean().where(p.size() == 12)})


def proxy_prices(mid: pd.DataFrame) -> pd.DataFrame:
    """Daily means of the within-day index, used for training days before the N2EX file starts (20 Sep 2021)."""
    s = mid.set_index("start").mid.tz_convert(TZ); day = delivery(s.index); h = s.index.hour; k = (h >= 7) & (h < 19)
    return pd.DataFrame({"base": s.groupby(day).mean(), "peak": s[k].groupby(day[k]).mean()})


# ------------------------------------------------------------------ state
def _asof(v, clock, day):
    q = pd.DataFrame({"publish": pd.Series(clock).astype(UTC).array, "day": pd.Series(day).astype("datetime64[ns]").array, "i": np.arange(len(day))}).sort_values("publish")
    return pd.merge_asof(q, v[["publish", "day", "value"]].astype({"publish": UTC, "day": "datetime64[ns]"}).sort_values("publish"), on="publish", by="day").sort_values("i").value.to_numpy()


def _wind_days(w):
    """Mean wind forecast per vintage and UK day; days covered for fewer than 20 hours are left out."""
    d = w.assign(day=w.target.dt.tz_convert(TZ).dt.tz_localize(None).dt.normalize().astype("datetime64[ns]"))
    g = d.groupby(["publish", "day"]).value.agg(["mean", "size"]).reset_index(); return g[g["size"] >= 20].rename(columns={"mean": "value"})


def build(raw: dict, start, end) -> pd.DataFrame:
    """raw: n2ex, mid, sp, wind, NDFD, OCNMFD, FOU2T14D. Clocks from `start` to `end` (UK dates, inclusive)."""
    days = pd.date_range(start, end); t = pd.DatetimeIndex([d + pd.Timedelta(hours=h) for d in days for h in HOURS])
    ck = pd.DataFrame({"today": t.normalize(), "hour": t.hour, "clock": t.tz_localize(TZ).tz_convert("UTC").astype(UTC)})
    P = daily_prices(raw["n2ex"]); first = P.index.min(); X = proxy_prices(raw["mid"]); P = pd.concat([X[X.index < first], P])
    P = P.reindex(pd.date_range(P.index.min(), max(P.index.max(), days[-1] + pd.Timedelta(days=AHEAD))))
    last = ck.today + pd.to_timedelta((ck.hour >= 11).astype(int), "D")            # latest delivery day with a known price
    for c in ("base", "peak"):
        for n, f in (("last", P[c].ffill(limit=2)), ("7", P[c].rolling(7, min_periods=5).mean()), ("28", P[c].rolling(28, min_periods=15).mean())): ck[f"{c}_{n}"] = f.reindex(last).to_numpy()
    ck["last_day"] = last.to_numpy()
    # within-day market: mean of the last 24 published hours, and the same hours of the day-ahead auction
    s = raw["mid"].drop_duplicates("start").set_index("start").mid.asfreq("30min"); known = ck.clock - pd.Timedelta(hours=1)
    ck["mid_24"] = s.rolling(48, min_periods=24).mean().reindex(known).to_numpy(); ck["mid_4"] = s.rolling(8, min_periods=4).mean().reindex(known).to_numpy()
    h = raw["n2ex"].reindex(s.index.floor("h")).to_numpy(); da = pd.Series(np.where(np.isfinite(h), h, s), index=s.index)
    ck["da_24"] = da.rolling(48, min_periods=24).mean().reindex(known).to_numpy(); ck["da_4"] = da.rolling(8, min_periods=4).mean().reindex(known).to_numpy()
    q = raw["sp"].drop_duplicates("start").set_index("start").sip.asfreq("30min"); ck["sip_24"] = q.rolling(48, min_periods=24).mean().reindex(known).to_numpy()
    # rows: clock x delivery day
    d = ck.loc[ck.index.repeat(AHEAD)].reset_index(drop=True); d["ahead"] = np.tile(np.arange(1, AHEAD + 1), len(ck)); d["day"] = (d.today + pd.to_timedelta(d.ahead, "D")).astype("datetime64[ns]")
    for c in ("base", "peak"):
        same = d.day - pd.to_timedelta(7 * np.ceil(((d.day - d.last_day).dt.days).clip(lower=1) / 7), "D")   # same weekday, latest known
        d[f"{c}_dow"] = P[c].reindex(same).to_numpy(); d[c] = P[c].reindex(d.day).to_numpy()
    d["settled"] = d.day <= d.last_day
    src = {"demand": raw["NDFD"], "margin": raw["OCNMFD"], **{f: raw["FOU2T14D"][raw["FOU2T14D"].fuel == f] for f in ("nuclear", "gas", "links")}, "wind": _wind_days(raw["wind"])}
    for n, v in src.items():
        d[n] = _asof(v, d.clock, d.day)
        prev = pd.date_range(days[0] - pd.Timedelta(days=9), days[-1]); own = pd.Series(_asof(v, pd.Series(prev.tz_localize(TZ).tz_convert("UTC").astype(UTC)), pd.Series(prev)), index=prev)
        d[n + "_7"] = own.rolling(7, min_periods=3).mean().shift(1).reindex(d.today).to_numpy()       # forecasts for the previous seven days
    w = d[d.ahead <= 2].groupby("clock").wind.mean(); d["wind_next"] = d.clock.map(w)
    dow = d.day.dt.dayofweek; doy = 2 * np.pi * d.day.dt.dayofyear / 365.25
    d["sat"], d["sun"], d["mon"], d["fri"] = ((dow == k).astype(float) for k in (5, 6, 0, 4)); d["yr_sin"], d["yr_cos"] = np.sin(doy), np.cos(doy)
    return d


def raw_history(folder: Path, cache: Path) -> dict:
    a = v1.raw_files(folder); b = v1.raw_api(a["sp"].start.max().floor("D") - pd.Timedelta(days=2), pd.Timestamp.now(tz="UTC").floor("h")); m = v1.merge(a, b)
    return {**{k: m[k] for k in ("sp", "mid", "wind")}, "n2ex": pull_n2ex(), **{n: tidy(n, pd.read_parquet(cache / f"{n}.parquet")) for n in DAILY}}


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True); cache = DATA / "raw"; cache.mkdir(exist_ok=True)
    now = pd.Timestamp.now(tz=TZ).tz_localize(None).normalize()
    raw = raw_history(Path(sys.argv[2]), cache); d = build(raw, START, now); d = d[d.clock <= pd.Timestamp.now(tz="UTC")]
    d.to_parquet(DATA / "state.parquet"); print(d.shape); print(d.groupby(d.day.dt.year).agg(lambda x: x.isna().mean() if x.name != "clock" else 0).T.round(3).to_string())
