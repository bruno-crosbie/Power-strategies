"""Download everything the GB market model needs. All sources are free and need no key.

  Generation by fuel and interconnector (FUELHH), national demand (INDO), unit availability as published two days ahead (UOU2T14D),
  unit schedules (PN), market index and system prices          Elexon Insights API
  Accepted wind reductions, N2EX day-ahead price               NESO Data Portal
  Embedded solar output and capacity                           Sheffield Solar PV_Live
  Daily gas price (System Average Price)                       ONS
  Monthly UK carbon price                                      inputs/uk_carbon.csv (gov.uk, UK ETS monthly average prices)
  Hourly day-ahead prices of neighbouring countries            ENTSO-E, from github.com/josepaulonunes/european-electricity-tracker

  python fetch.py [table ...]       update the cache in data/raw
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

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
ELEXON, NESO = "https://data.elexon.co.uk/bmrs/api/v1", "https://api.neso.energy"
EUROPE = "https://raw.githubusercontent.com/josepaulonunes/european-electricity-tracker/main/data/europe_prices.csv"
SAP = "https://www.ons.gov.uk/economy/economicoutputandproductivity/output/datasets/systemaveragepricesapofgas"
UK = "Europe/London"
START = "2022-01-01"
D = pd.Timedelta(days=1)
HALF = pd.Timedelta(minutes=30)
THERMAL = ["CCGT", "OCGT", "COAL", "BIOMASS"]
_s = requests.Session()
_s.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=16))


def get(url, params=None, retries=5):
    for a in range(retries):
        try:
            r = _s.get(url, params=params, timeout=180)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(2 * (a + 1))
    raise RuntimeError(f"download failed: {url} {str(params)[:200]}")


def pmap(fn, items, n=6):
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(fn, items))


def utc(x):
    return pd.to_datetime(x, utc=True).astype("datetime64[ns, UTC]")


def today():
    return pd.Timestamp.now(tz="UTC").floor("D")


def fuel(t0):
    def one(a):
        rows = get(f"{ELEXON}/datasets/FUELHH/stream", {"settlementDateFrom": f"{a:%F}", "settlementDateTo": f"{a + 6 * D:%F}"}).json()
        return pd.DataFrame(rows)[["startTime", "fuelType", "generation"]]
    df = pd.concat(pmap(one, pd.date_range(t0, today(), freq="7D")))
    return pd.DataFrame({"t": utc(df.startTime), "fuel": df.fuelType.values, "mw": df.generation.astype("float32").values})


def demand(t0):
    def one(a):
        return get(f"{ELEXON}/datasets/INDO", {"publishDateTimeFrom": f"{a:%F}T00:00Z", "publishDateTimeTo": f"{a + 7 * D:%F}T00:00Z"}).json()["data"]
    df = pd.DataFrame(sum(pmap(one, pd.date_range(t0, today(), freq="7D")), []))
    return pd.DataFrame({"t": utc(df.startTime), "v": df.demand.astype(float)})


def mid(t0):
    def one(a):
        return get(f"{ELEXON}/datasets/MID", {"from": f"{a:%F}T00:00Z", "to": f"{a + 7 * D:%F}T00:00Z", "dataProviders": "APXMIDP"}).json()["data"]
    df = pd.DataFrame(sum(pmap(one, pd.date_range(t0, today(), freq="7D")), []))
    df = df[df.volume > 0]
    return pd.DataFrame({"t": utc(df.startTime), "v": df.price.astype(float), "volume": df.volume.astype(float)})


def system(t0):
    rows = sum(pmap(lambda d: get(f"{ELEXON}/balancing/settlement/system-prices/{d:%F}").json()["data"], pd.date_range(t0, today(), freq="D")), [])
    df = pd.DataFrame(rows)
    return pd.DataFrame({"t": utc(df.startTime), "sip": df.systemSellPrice.astype(float), "niv": df.netImbalanceVolume.astype(float)})


def availability(t0):
    """Output each unit says it can deliver on day D, as published at 16:00 UTC on D-2: known before the day-ahead auction on D-1."""
    def one(d):
        a = d - 2 * D
        for h in (16, 15, 14, 13, 12, 10, 8):
            rows = get(f"{ELEXON}/datasets/UOU2T14D/stream", {"publishDateTimeFrom": f"{a:%F}T{h:02d}:00Z", "publishDateTimeTo": f"{a:%F}T{h:02d}:59Z"}).json()
            rows = [(r["bmUnit"] or r["nationalGridBmUnit"], r["fuelType"], r["outputUsable"]) for r in rows if r["forecastDate"] == f"{d:%F}"]
            if rows:
                return pd.DataFrame(rows, columns=["unit", "fuel", "mw"]).assign(day=d.tz_localize(None))
        return None
    parts = [x for x in pmap(one, pd.date_range(t0, today() + 2 * D, freq="D"), 8) if x is not None]
    return pd.concat(parts)[["day", "unit", "fuel", "mw"]].drop_duplicates(["day", "unit"], keep="last")


def schedule(t0):
    """Average scheduled output of each gas, coal and biomass unit per half-hour. This is the market position before balancing actions."""
    a = pd.read_parquet(RAW / "availability.parquet")
    units = sorted(a[a.fuel.isin(THERMAL)].unit.unique())
    jobs = [(d, units[i:i + 30]) for d in pd.date_range(t0, today(), freq="7D") for i in range(0, len(units), 30)]

    def one(job):
        d, u = job
        x = pd.DataFrame(get(f"{ELEXON}/datasets/PN/stream", {"from": f"{d:%F}T00:00Z", "to": f"{d + 7 * D:%F}T00:00Z", "bmUnit": u}).json())
        if x.empty:
            return None
        f, e = utc(x.timeFrom), utc(x.timeTo)
        w = (e - f) / HALF
        g = (w * (x.levelFrom + x.levelTo) / 2).groupby([f.dt.floor("30min"), x.bmUnit]).sum()
        g = g[g != 0].reset_index()
        g.columns = ["t", "unit", "mw"]
        return g
    x = pd.concat([p for p in pmap(one, jobs, 8) if p is not None])
    return x.astype({"mw": "float32"})


def curtailed(t0):
    """Accepted reductions of wind farms. The file states average MW per half-hour."""
    parts = []
    for r in get(f"{NESO}/api/3/action/package_show", {"id": "wind-bmu-boa-volumes"}).json()["result"]["resources"]:
        fy = r["name"].split()[-1]
        if fy[:2] == "20" and pd.Timestamp(f"{int(fy[:4]) + 1}-04-01", tz="UTC") > t0:
            parts.append(pd.read_csv(io.BytesIO(get(r["url"]).content), encoding="latin1"))
    b = pd.concat(parts)
    t = pd.to_datetime(b.Date, format="mixed").dt.tz_localize(UK).dt.tz_convert("UTC") + pd.to_timedelta((b.Settlement_Period - 1) * 30, unit="m")
    v = (-pd.to_numeric(b.BOA_Volume, errors="coerce").clip(upper=0)).groupby(t.astype("datetime64[ns, UTC]")).sum()
    v = v[v.index >= t0]
    return pd.DataFrame({"t": v.index, "v": v.values})


def solar(t0):
    def one(a):
        r = get("https://api.pvlive.uk/pvlive/api/v4/gsp/0", {"start": f"{a:%F}T00:00:00", "end": f"{a + 90 * D:%F}T00:00:00",
                                                                "extra_fields": "installedcapacity_mwp"}).json()
        return pd.DataFrame(r["data"], columns=r["meta"])
    df = pd.concat(pmap(one, pd.date_range(t0, today(), freq="90D"), 3))
    return pd.DataFrame({"t": utc(df.datetime_gmt) - HALF, "v": df.generation_mw.astype(float), "cap": df.installedcapacity_mwp.astype(float)})


def auction(t0):
    r = pd.read_csv(io.StringIO(get(f"{NESO}/datastore/dump/4f27eea5-7038-4f73-9740-e3e4ad47c26a").text))
    df = pd.DataFrame({"t": utc(r.Date + " " + r["Delivery Period"].str[:5]), "v": r.Price.astype(float)})
    return df[df.t >= t0]


def gas(t0):
    link = re.search(r'href="(/file\?uri=[^"]+\.xlsx)"', get(SAP).text)[1]
    x = pd.read_excel(io.BytesIO(get("https://www.ons.gov.uk" + link).content), sheet_name="1.Daily SAP Gas", header=None).iloc[:, :2]
    x.columns = ["day", "v"]
    x["day"] = pd.to_datetime(x.day, errors="coerce")
    x["v"] = pd.to_numeric(x.v, errors="coerce") * 10                       # p/kWh to GBP/MWh, higher heating value
    x = x.dropna()
    return x[x.day >= t0.tz_localize(None) - 40 * D]


def europe(t0):
    x = pd.read_csv(io.StringIO(get(EUROPE).text))
    x["t"] = utc(x.pop("time_utc"))
    return x[x.t >= t0 - 40 * D][["t", "FR", "BE", "NL", "DK_1", "IE_SEM", "DE_LU", "NO_2"] if "NO_2" in x else ["t", "FR", "BE", "NL", "DK_1", "IE_SEM", "DE_LU", "NO_1"]]


TABLES = {"fuel": (fuel, ["t", "fuel"]), "demand": (demand, ["t"]), "mid": (mid, ["t"]), "system": (system, ["t"]),
          "curtailed": (curtailed, ["t"]), "solar": (solar, ["t"]), "auction": (auction, ["t"]), "gas": (gas, ["day"]), "europe": (europe, ["t"]),
          "availability": (availability, ["day", "unit"]), "schedule": (schedule, ["t", "unit"])}
WHOLE = {"gas", "europe", "auction"}                                       # one file: always replaced


def update(names=None):
    RAW.mkdir(parents=True, exist_ok=True)
    for n in names or TABLES:
        fn, keys = TABLES[n]
        f, t0, old, clock = RAW / f"{n}.parquet", pd.Timestamp(START, tz="UTC"), None, time.time()
        if f.exists() and n not in WHOLE:
            old = pd.read_parquet(f)
            k = old[keys[0]]
            last = k.max() if k.dt.tz else k.max().tz_localize("UTC")
            t0 = max(t0, last.floor("D") - 4 * D)
            old = old[k < (t0 if k.dt.tz else t0.tz_localize(None))]
        x = fn(t0)
        x = pd.concat([old, x]) if old is not None and len(old) else x
        x = x.drop_duplicates(keys, keep="last").sort_values(keys).reset_index(drop=True)
        x.to_parquet(f)
        print(f"{n:<13}{len(x):>10,} rows, {x[keys[0]].min():%F} to {x[keys[0]].max():%F}, {time.time() - clock:.0f} s", flush=True)


if __name__ == "__main__":
    update(sys.argv[1:])
