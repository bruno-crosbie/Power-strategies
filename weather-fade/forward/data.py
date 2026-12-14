"""Data for the forward-contract weather fade. All free, no keys.

  Forward prices   Ofgem wholesale market indicators: weekly volume-weighted average of GB quarterly
                   forward contracts, power (£/MWh) and gas (p/therm), from broker data. The chart data
                   is served by everviz (app.everviz.com), which Ofgem embeds.
  Spot power       Elexon market index (MID, APX), daily average                 data.elexon.co.uk
  Wind             Elexon FUELHH metered wind, daily average MW                    data.elexon.co.uk
  Temperature      Elexon TEMP, GB daily temperature (from 2021)                  data.elexon.co.uk
"""
from __future__ import annotations

import io
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

DATA = Path(__file__).resolve().parent / "data"
DATA.mkdir(exist_ok=True)
ELEXON = "https://data.elexon.co.uk/bmrs/api/v1"
OFGEM_CHARTS = {"power": "0eDBSsofl", "gas": "xQHwOz4nR"}   # everviz ids of Ofgem's two forward charts
START = "2020-06-01"
session = requests.Session()


def get(url, params=None, retries=6):
    for a in range(retries):
        try:
            r = session.get(url, params=params, timeout=120)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(3 * (a + 1))
    raise RuntimeError(f"download failed: {url} {params}")


def load(name):
    return pd.read_pickle(DATA / f"{name}.pkl")


def forwards() -> pd.DataFrame:
    """Weekly forward prices. week = Monday the trading week starts (UK)."""
    out = None
    for name, cid in OFGEM_CHARTS.items():
        js = get(f"https://app.everviz.com/inject/{cid}/").text
        options = json.loads(re.search(r"var options = (\{.*?\});\s*\n", js, re.S).group(1))
        df = pd.read_csv(io.StringIO(options["data"]["csv"]))
        df.columns = ["week", name]
        df["week"] = pd.to_datetime(df.week, format="%d/%m/%Y")
        out = df if out is None else out.merge(df, on="week", how="outer")
    out = out.sort_values("week").reset_index(drop=True)
    out.to_pickle(DATA / "forwards.pkl")
    return out


def _chunks(days=7):
    t, end = pd.Timestamp(START), pd.Timestamp.now().normalize()
    while t < end:
        yield t, min(t + pd.Timedelta(days=days - 1), end)
        t += pd.Timedelta(days=days)


def spot() -> pd.DataFrame:
    def one(c):
        return get(f"{ELEXON}/datasets/MID", {"from": f"{c[0]:%Y-%m-%d}T00:00Z", "to": f"{c[1] + pd.Timedelta(days=1):%Y-%m-%d}T00:00Z",
                                             "dataProviders": "APXMIDP"}).json()["data"]
    with ThreadPoolExecutor(8) as ex:
        rows = sum(ex.map(one, list(_chunks())), [])
    df = pd.DataFrame(rows)
    df = df[(df.dataProvider == "APXMIDP") & (df.volume > 0)].drop_duplicates("startTime")
    df["day"] = pd.to_datetime(df.settlementDate)
    out = df.groupby("day").price.mean().rename("spot").reset_index()
    out.to_pickle(DATA / "spot.pkl")
    return out


def wind() -> pd.DataFrame:
    def one(c):
        return get(f"{ELEXON}/datasets/FUELHH", {"settlementDateFrom": f"{c[0]:%Y-%m-%d}", "settlementDateTo": f"{c[1]:%Y-%m-%d}",
                                                "fuelType": "WIND"}).json()["data"]
    with ThreadPoolExecutor(8) as ex:
        rows = sum(ex.map(one, list(_chunks())), [])
    df = pd.DataFrame(rows).drop_duplicates("startTime")
    df["day"] = pd.to_datetime(df.settlementDate)
    out = df.groupby("day").generation.mean().rename("wind_mw").reset_index()
    out.to_pickle(DATA / "wind.pkl")
    return out


def temperature() -> pd.DataFrame:
    def one(c):
        return get(f"{ELEXON}/datasets/TEMP", {"publishDateTimeFrom": f"{c[0]:%Y-%m-%d}T00:00Z",
                                              "publishDateTimeTo": f"{c[1] + pd.Timedelta(days=1):%Y-%m-%d}T00:00Z"}).json()["data"]
    with ThreadPoolExecutor(8) as ex:
        rows = sum(ex.map(one, list(_chunks(30))), [])
    df = pd.DataFrame(rows).drop_duplicates("measurementDate")
    out = pd.DataFrame({"day": pd.to_datetime(df.measurementDate), "temp": df.temperature}).sort_values("day")
    out.to_pickle(DATA / "temp.pkl")
    return out


def download_all():
    for fn in (forwards, spot, wind, temperature):
        t = time.time()
        print(f"  {fn.__name__:<12} {len(fn()):>6} rows ({time.time() - t:.0f}s)", flush=True)


if __name__ == "__main__":
    download_all()
