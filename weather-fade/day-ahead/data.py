"""Downloads every input. All sources are free and need no account or key.

  N2EX GB day-ahead price (hourly)        NESO Data Portal       api.neso.energy
  Intraday market index price (MID)       Elexon Insights API    data.elexon.co.uk
  Imbalance (system) price                Elexon Insights API    data.elexon.co.uk
  Metered wind output (FUELHH)            Elexon Insights API    data.elexon.co.uk
  Weather forecasts as issued, by lead    Open-Meteo archive     previous-runs-api.open-meteo.com

Each function caches a tidy table in data/<name>.pkl and returns it. Times are UTC hour starts.
"""
from __future__ import annotations

import io
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from config import DATA, MODELS, PRICE_START, SOLAR_SITES, START, TEMP_SITES, WIND_SITES

ELEXON = "https://data.elexon.co.uk/bmrs/api/v1"
N2EX_CSV = "https://api.neso.energy/datastore/dump/4f27eea5-7038-4f73-9740-e3e4ad47c26a"
OPEN_METEO = "https://previous-runs-api.open-meteo.com/v1/forecast"

session = requests.Session()


def get(url, params=None, retries=6, timeout=180):
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"download failed: {url} {params}")


def _save(df, name):
    df.to_pickle(DATA / f"{name}.pkl")
    return df


def load(name):
    return pd.read_pickle(DATA / f"{name}.pkl")


def _end():
    return pd.Timestamp.now(tz="UTC").floor("D") + pd.Timedelta(days=2)


# ------------------------------------------------------------------ prices

def day_ahead_prices() -> pd.DataFrame:
    """N2EX GB day-ahead auction price, £/MWh, one row per delivery hour.
    The file lists 24 rows on every day, clock-change days included, so its times are UTC."""
    df = pd.read_csv(io.StringIO(get(N2EX_CSV).text))
    start = df["Delivery Period"].str.slice(0, 5)
    t = pd.to_datetime(df.Date + " " + start, utc=True)
    out = pd.DataFrame({"hour": t, "da": df.Price.astype(float)})
    out = out[out.hour >= pd.Timestamp(PRICE_START, tz="UTC")]
    return _save(out.drop_duplicates("hour").sort_values("hour").reset_index(drop=True), "da")


def _weeks(start, end):
    t = pd.Timestamp(start, tz="UTC")
    while t < end:
        yield t, min(t + pd.Timedelta(days=7), end)
        t += pd.Timedelta(days=7)


def intraday_prices() -> pd.DataFrame:
    """Elexon market index (APX/EPEX continuous), half-hourly, volume-weighted into hourly prices."""
    def one(w):
        return get(f"{ELEXON}/datasets/MID", {"from": w[0].strftime("%Y-%m-%dT%H:%MZ"),
                                             "to": w[1].strftime("%Y-%m-%dT%H:%MZ"),
                                             "dataProviders": "APXMIDP"}).json()["data"]
    with ThreadPoolExecutor(8) as ex:
        rows = sum(ex.map(one, list(_weeks(PRICE_START, _end()))), [])
    df = pd.DataFrame(rows)
    df = df[(df.dataProvider == "APXMIDP") & (df.volume > 0)].drop_duplicates("startTime")
    df["hour"] = pd.to_datetime(df.startTime, utc=True).dt.floor("h")
    df["pv"] = df.price * df.volume
    g = df.groupby("hour").agg(pv=("pv", "sum"), volume=("volume", "sum"), n=("pv", "size"))
    g = g[g.n == 2]                                    # need both half-hours
    out = pd.DataFrame({"hour": g.index, "mid": g.pv / g.volume, "mid_volume": g.volume}).reset_index(drop=True)
    return _save(out, "mid")


def imbalance_prices() -> pd.DataFrame:
    """Elexon single imbalance (system) price, averaged into hourly prices. Used only as a stress test."""
    days = pd.date_range(pd.Timestamp(PRICE_START, tz="UTC"), _end() - pd.Timedelta(days=2), freq="D")
    def one(d):
        try:
            return get(f"{ELEXON}/balancing/settlement/system-prices/{d:%Y-%m-%d}", retries=3).json()["data"]
        except RuntimeError:
            return []
    with ThreadPoolExecutor(8) as ex:
        rows = sum(ex.map(one, days), [])
    df = pd.DataFrame(rows).drop_duplicates("startTime")
    df["hour"] = pd.to_datetime(df.startTime, utc=True).dt.floor("h")
    out = df.groupby("hour").systemSellPrice.mean().rename("sip").reset_index()
    return _save(out, "sip")


def metered_wind() -> pd.DataFrame:
    """Elexon FUELHH metered wind output (MW), hourly mean. Only used to check the thesis, never as a model input."""
    def one(w):
        return get(f"{ELEXON}/datasets/FUELHH", {"settlementDateFrom": str(w[0].date()),
                                                "settlementDateTo": str((w[0] + pd.Timedelta(days=6)).date()),
                                                "fuelType": "WIND"}).json()["data"]
    with ThreadPoolExecutor(8) as ex:
        rows = sum(ex.map(one, list(_weeks(PRICE_START, _end()))), [])
    df = pd.DataFrame(rows).drop_duplicates("startTime")
    df["hour"] = pd.to_datetime(df.startTime, utc=True).dt.floor("h")
    out = df.groupby("hour").generation.mean().rename("wind_mw").reset_index()
    return _save(out, "wind_actual")


# ------------------------------------------------------------------ weather forecasts

def _forecast(lat, lon, var, model) -> pd.DataFrame:
    leads = [0, 1, 2, 3]
    cols = [var if k == 0 else f"{var}_previous_day{k}" for k in leads]
    params = {"latitude": lat, "longitude": lon, "hourly": ",".join(cols), "models": model,
              "start_date": START, "end_date": (_end() - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
              "timezone": "GMT", "wind_speed_unit": "ms"}
    h = get(OPEN_METEO, params).json()["hourly"]
    df = pd.DataFrame(h)
    df["hour"] = pd.to_datetime(df.pop("time"), utc=True)
    return df.rename(columns=dict(zip(cols, [f"lead{k}" for k in leads])))


def forecasts() -> pd.DataFrame:
    """Long table: hour, var, site, model, leadK = value from the run started ~K days (24K h, 6-hourly runs) earlier."""
    jobs = [("wind_speed_100m", s, ll, m) for s, ll in WIND_SITES.items() for m in MODELS]
    jobs += [("temperature_2m", s, ll, "ecmwf_ifs025") for s, ll in TEMP_SITES.items()]
    jobs += [("shortwave_radiation", s, ll, "ecmwf_ifs025") for s, ll in SOLAR_SITES.items()]
    def one(j):
        var, site, (lat, lon), model = j
        df = _forecast(lat, lon, var, model)
        df["var"], df["site"], df["model"] = var, site, model
        return df
    with ThreadPoolExecutor(4) as ex:
        frames = list(ex.map(one, jobs))
    return _save(pd.concat(frames, ignore_index=True), "forecasts")


def download_all():
    for name, fn in [("day-ahead prices", day_ahead_prices), ("intraday prices", intraday_prices),
                     ("imbalance prices", imbalance_prices), ("metered wind", metered_wind),
                     ("weather forecasts", forecasts)]:
        t = time.time()
        df = fn()
        print(f"  {name:<18} {len(df):>8,} rows  ({time.time() - t:.0f}s)", flush=True)


if __name__ == "__main__":
    download_all()
