"""Round-3 inputs: what the market could actually see before the 09:50 UK auction on D-1.

  Elexon WINDFOR   GB wind generation forecast, every vintage with its publish time   data.elexon.co.uk
  Elexon NDF       national demand forecast, every vintage                              data.elexon.co.uk
  Elexon DGWS      day-ahead solar forecast: published ~16:45 on D-1, AFTER the auction, so not usable
  ONS SAP          daily System Average Price of gas (published weekly)                 www.ons.gov.uk
  Open-Meteo       ECMWF IFS 9 km single run started 00Z on D-1 (public ~07-08 UTC), from Mar 2024:
                   `python data3.py single-runs`. NOT used in round 3: the shared cloud IP had hit Open-Meteo's
                   free daily limit. Elexon's own forecasts (built on fresh weather runs) are used instead.

For each delivery day D we keep, per delivery hour, the LATEST vintage published at or before
09:00 UK on D-1. Nothing published after that is used as a model input.
"""
from __future__ import annotations

import io
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from config import DATA, SOLAR_SITES, TEMP_SITES, TZ, WIND_SITES

ELEXON = "https://data.elexon.co.uk/bmrs/api/v1"
CACHE = Path(__file__).resolve().parent / "cache"      # committed: Open-Meteo runs fetched in Actions
CACHE.mkdir(exist_ok=True)
START3 = "2021-10-01"
KWH_PER_THERM = 29.3071
session = requests.Session()


def get(url, params=None, retries=6, timeout=120):
    for a in range(retries):
        try:
            r = session.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r
            if r.status_code == 429 or "limit exceeded" in r.text:
                time.sleep(60)
        except requests.RequestException:
            pass
        time.sleep(3 * (a + 1))
    raise RuntimeError(f"download failed: {url} {params}")


def _days(start=START3):
    return pd.date_range(start, pd.Timestamp.now().normalize(), freq="D")


def _decision_utc(delivery_day: pd.Series) -> pd.Series:
    """09:00 UK on D-1, in UTC."""
    local = (delivery_day - pd.Timedelta(days=1) + pd.Timedelta(hours=9)).dt.tz_localize(TZ)
    return local.dt.tz_convert("UTC")


def _delivery_day(hour_utc: pd.Series) -> pd.Series:
    return (hour_utc.dt.tz_convert(TZ) + pd.Timedelta(hours=1)).dt.tz_localize(None).dt.normalize()


def _vintages(dataset: str, value: str, extra=None) -> pd.DataFrame:
    """All vintages published in [START3, now], one request per publish day."""
    def one(d):
        p = {"publishDateTimeFrom": f"{d:%Y-%m-%d}T00:00Z", "publishDateTimeTo": f"{d + pd.Timedelta(days=1):%Y-%m-%d}T00:00Z"}
        p.update(extra or {})
        try:
            return get(f"{ELEXON}/datasets/{dataset}", p).json()["data"]
        except RuntimeError:
            return []
    with ThreadPoolExecutor(8) as ex:
        rows = sum(ex.map(one, _days()), [])
    df = pd.DataFrame(rows)
    df["publishTime"] = pd.to_datetime(df.publishTime, utc=True)
    df["startTime"] = pd.to_datetime(df.startTime, utc=True)
    return df


def _as_of_decision(df: pd.DataFrame, value: str, name: str) -> pd.DataFrame:
    """Hourly value from the latest vintage published by 09:00 UK on D-1 for each delivery hour."""
    df = df.assign(hour=df.startTime.dt.floor("h"))
    df["delivery_day"] = _delivery_day(df.hour)
    df = df[df.publishTime <= _decision_utc(df.delivery_day)]
    latest = df.groupby("hour").publishTime.transform("max")
    df = df[df.publishTime == latest]
    out = df.groupby("hour").agg(**{name: (value, "mean"), f"{name}_published": ("publishTime", "max")}).reset_index()
    return out


def elexon_forecasts() -> pd.DataFrame:
    t = time.time()
    wind = _as_of_decision(_vintages("WINDFOR", "generation"), "generation", "elexon_wind_fc")
    print(f"  WINDFOR {len(wind):,} hours ({time.time() - t:.0f}s)", flush=True)
    ndf = _vintages("NDF", "demand")
    ndf = _as_of_decision(ndf[ndf.boundary == "N"] if "boundary" in ndf else ndf, "demand", "elexon_demand_fc")
    print(f"  NDF {len(ndf):,} hours ({time.time() - t:.0f}s)", flush=True)
    dg = _vintages("DGWS", "quantity")
    dg = dg[dg.processType == "Day ahead"]
    solar = dg[dg.businessType.str.contains("Solar", case=False)]
    solar = _as_of_decision(solar.groupby(["startTime", "publishTime"], as_index=False).quantity.sum(), "quantity", "elexon_solar_fc")
    print(f"  DGWS solar {len(solar):,} hours ({time.time() - t:.0f}s)", flush=True)
    out = wind.merge(ndf, on="hour", how="outer").merge(solar, on="hour", how="outer").sort_values("hour")
    out.to_pickle(DATA / "elexon_fc.pkl")
    return out


def gas_sap() -> pd.DataFrame:
    """Daily gas System Average Price, p/therm. ONS publishes weekly, so features lag it by 10 days."""
    page = get("https://www.ons.gov.uk/economy/economicoutputandproductivity/output/datasets/systemaveragepricesapofgas").text
    link = re.search(r'href="(/file\?uri=[^"]+\.xlsx)"', page).group(1)
    raw = pd.read_excel(io.BytesIO(get("https://www.ons.gov.uk" + link).content), sheet_name="1.Daily SAP Gas", header=None)
    hdr = raw.index[raw[0].astype(str).str.strip().eq("Date")][0]
    df = raw.iloc[hdr + 1:, :2]
    df.columns = ["day", "p_kwh"]
    df["day"] = pd.to_datetime(df.day, errors="coerce")
    df["gas_sap"] = pd.to_numeric(df.p_kwh, errors="coerce") * KWH_PER_THERM
    df = df.dropna()[["day", "gas_sap"]].sort_values("day")
    df.to_pickle(DATA / "gas_sap.pkl")
    return df


# ------------------------------------------------------------------ Open-Meteo single runs (run in Actions)
SITES = {**{f"wind_{k}": v for k, v in WIND_SITES.items()}, **{f"temp_{k}": v for k, v in TEMP_SITES.items()},
         **{f"solar_{k}": v for k, v in SOLAR_SITES.items()}}
SINGLE_RUN_START = "2024-03-15"


def single_runs(start=SINGLE_RUN_START):
    """ECMWF IFS 9 km, run 00Z on each day R: hourly 100 m wind, 2 m temperature, solar radiation for R+1 (UTC
    hours 22:00 on R to 23:00 on R+1, covering delivery day R+1). One request per run, all sites at once.
    Writes cache/ifs_00z_<year>.csv.gz; skips runs already cached."""
    names = list(SITES)
    lats = ",".join(str(SITES[n][0]) for n in names)
    lons = ",".join(str(SITES[n][1]) for n in names)
    for year in range(pd.Timestamp(start).year, pd.Timestamp.now().year + 1):
        f = CACHE / f"ifs_00z_{year}.csv.gz"
        have = pd.read_csv(f, parse_dates=["run"]) if f.exists() else pd.DataFrame(columns=["run"])
        done = set(pd.to_datetime(have.run).dt.strftime("%Y-%m-%d"))
        runs = [r for r in pd.date_range(max(pd.Timestamp(start), pd.Timestamp(f"{year}-01-01")),
                                          min(pd.Timestamp.now().normalize() - pd.Timedelta(days=1), pd.Timestamp(f"{year}-12-31")))
                if r.strftime("%Y-%m-%d") not in done]
        frames = [have] if len(have) else []
        for i, r in enumerate(runs):
            p = {"latitude": lats, "longitude": lons, "run": f"{r:%Y-%m-%d}T00:00", "models": "ecmwf_ifs",
                 "hourly": "wind_speed_100m,temperature_2m,shortwave_radiation", "wind_speed_unit": "ms",
                 "forecast_days": 3, "timezone": "GMT"}
            try:
                js = get("https://single-runs-api.open-meteo.com/v1/forecast", p, retries=4).json()
            except RuntimeError:
                print(f"    failed run {r:%Y-%m-%d}", flush=True)
                continue
            js = js if isinstance(js, list) else [js]
            for n, loc in zip(names, js):
                h = pd.DataFrame(loc["hourly"])
                h["time"] = pd.to_datetime(h.time)
                h = h[(h.time >= r + pd.Timedelta(hours=22)) & (h.time < r + pd.Timedelta(days=2))]
                h["run"], h["site"] = r, n
                frames.append(h)
            if i % 50 == 0:
                print(f"    {year}: {i}/{len(runs)} runs", flush=True)
            time.sleep(0.3)
        if frames:
            pd.concat(frames, ignore_index=True).to_csv(f, index=False, compression="gzip")


if __name__ == "__main__":
    if "single-runs" in sys.argv:
        single_runs()
    else:
        print("ONS gas", len(gas_sap()), flush=True)
        elexon_forecasts()
