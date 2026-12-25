"""Downloads every input of the battery optimiser. All sources are free and need no key.

  N2EX GB day-ahead price, hourly              NESO Data Portal
  Market index price (MID), half-hourly        Elexon Insights API    intraday price proxy
  System (imbalance) price, half-hourly        Elexon Insights API
  Wind and demand forecasts, every vintage     Elexon WINDFOR, NDF    latest version public by 09:00 UK on D-1
  Response and reserve auction results         NESO Data Portal       DC, DM, DR, balancing, quick and slow reserve
  Gas system average price, daily              ONS                    lagged 10 days, as published weekly
  System frequency, 15 s                       Elexon FREQ            energy delivered under each response service
  Physical notifications by unit               Elexon PN              real battery schedules
  Accepted bid/offer volume and cashflow       Elexon DISPTAV, EBOCF  real battery balancing income
  Network charges, capacity market terms       NESO Data Portal

  python fetch.py market     prices, forecasts, auctions, gas (what the daily run needs)
  python fetch.py frequency  frequency statistics per 4-hour block
  python fetch.py fleet      real battery units (about 25 minutes for two years)

Tables are cached in data/*.parquet and only missing days are requested again.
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

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
DATA.mkdir(exist_ok=True)
ELEXON = "https://data.elexon.co.uk/bmrs/api/v1"
NESO = "https://api.neso.energy"
TZ = "Europe/London"
START = "2023-10-01"
FLEET_START = "2024-12-01"

EAC_SUMMARY = ["ab130833-3ce4-4361-90fb-69fa3cf30f15",   # FY2024
               "be55ee51-b79e-47da-b71e-a0f8865d9d66",   # FY2025
               "596f29ac-0387-4ba4-a6d3-95c243140707"]   # current year
EAC_UNITS = ["2fc9dd7e-5274-40e3-abf4-6d31b30f21c6", "c312358e-87da-480e-88cc-d45c1dce1b41",
             "a63ab354-7e68-44c2-ad96-c6f920c30e85"]
session = requests.Session()
session.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=16))


def get(url, params=None, retries=6, timeout=180):
    for a in range(retries):
        try:
            r = session.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(2 * (a + 1))
    raise RuntimeError(f"download failed: {url} {params}")


def load(name):
    return pd.read_parquet(DATA / f"{name}.parquet")


def _save(df, name):
    df.to_parquet(DATA / f"{name}.parquet", index=False)
    print(f"  {name:<14} {len(df):>9,} rows", flush=True)
    return df


def _old(name, col, overlap=pd.Timedelta(days=4)):
    """Cached rows older than the overlap window, and the time to restart the download from."""
    f = DATA / f"{name}.parquet"
    if not f.exists():
        return None, pd.Timestamp(START, tz="UTC")
    df = pd.read_parquet(f)
    cut = df[col].max().floor("D") - overlap
    return df[df[col] < cut], cut


def _now():
    return pd.Timestamp.now(tz="UTC").floor("D") + pd.Timedelta(days=2)


def _pmap(fn, items, workers=8):
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(fn, items))


# ---------------------------------------------------------------- market prices
def day_ahead():
    raw = pd.read_csv(io.StringIO(get(f"{NESO}/datastore/dump/4f27eea5-7038-4f73-9740-e3e4ad47c26a").text))
    t = pd.to_datetime(raw.Date + " " + raw["Delivery Period"].str[:5], utc=True)      # file is in UTC
    df = pd.DataFrame({"t": t, "da": raw.Price.astype(float)}).drop_duplicates("t").sort_values("t")
    return _save(df[df.t >= pd.Timestamp(START, tz="UTC")], "da")


def market_index():
    old, t0 = _old("mid", "t")
    weeks = pd.date_range(t0, _now(), freq="7D")
    def one(w):
        return get(f"{ELEXON}/datasets/MID", {"from": f"{w:%Y-%m-%dT%H:%MZ}", "to": f"{w + pd.Timedelta(days=7):%Y-%m-%dT%H:%MZ}",
                                             "dataProviders": "APXMIDP"}).json()["data"]
    df = pd.DataFrame(sum(_pmap(one, weeks), []))
    df = df[df.volume > 0]
    df = pd.DataFrame({"t": pd.to_datetime(df.startTime, utc=True), "mid": df.price.astype(float), "vol": df.volume.astype(float)})
    return _save(pd.concat([old, df]).drop_duplicates("t", keep="last").sort_values("t"), "mid")


def system_price():
    old, t0 = _old("sip", "t")
    days = pd.date_range(t0, _now() - pd.Timedelta(days=2), freq="D")
    def one(d):
        try:
            return get(f"{ELEXON}/balancing/settlement/system-prices/{d:%Y-%m-%d}", retries=2).json()["data"]
        except RuntimeError:
            return []
    df = pd.DataFrame(sum(_pmap(one, days), []))
    df = pd.DataFrame({"t": pd.to_datetime(df.startTime, utc=True), "sip": df.systemSellPrice.astype(float),
                       "niv": df.netImbalanceVolume.astype(float)})
    return _save(pd.concat([old, df]).drop_duplicates("t", keep="last").sort_values("t"), "sip")


def gas():
    page = get("https://www.ons.gov.uk/economy/economicoutputandproductivity/output/datasets/systemaveragepricesapofgas").text
    link = re.search(r'href="(/file\?uri=[^"]+\.xlsx)"', page).group(1)
    raw = pd.read_excel(io.BytesIO(get("https://www.ons.gov.uk" + link).content), sheet_name="1.Daily SAP Gas", header=None)
    h = raw.index[raw[0].astype(str).str.strip().eq("Date")][0]
    df = raw.iloc[h + 1:, :2].set_axis(["day", "gas"], axis=1)
    df["day"] = pd.to_datetime(df.day, errors="coerce")
    df["gas"] = pd.to_numeric(df.gas, errors="coerce") * 10          # p/kWh to £/MWh
    return _save(df.dropna().sort_values("day"), "gas")


def forecasts():
    """Per delivery hour (UTC), the latest wind and demand forecast published by 09:00 UK on D-1.
    The delivery day runs 23:00 to 23:00 UK time, the same as the electricity forward agreement (EFA) day."""
    old, t0 = _old("fc", "t", pd.Timedelta(days=3))
    days = pd.date_range(t0 - pd.Timedelta(days=2), pd.Timestamp.now(tz="UTC").floor("D"), freq="D")
    out = None
    for ds, val, name in (("WINDFOR", "generation", "wind_fc"), ("NDF", "demand", "demand_fc")):
        def one(d):
            return get(f"{ELEXON}/datasets/{ds}", {"publishDateTimeFrom": f"{d:%Y-%m-%d}T00:00Z",
                                                  "publishDateTimeTo": f"{d + pd.Timedelta(days=1):%Y-%m-%d}T00:00Z"}).json()["data"]
        df = pd.DataFrame(sum(_pmap(one, days), []))
        if "boundary" in df:
            df = df[df.boundary == "N"]
        df["t"] = pd.to_datetime(df.startTime, utc=True).dt.floor("h")
        df["pub"] = pd.to_datetime(df.publishTime, utc=True)
        cutoff = (efa_day(df.t) - pd.Timedelta(hours=15)).dt.tz_localize(TZ).dt.tz_convert("UTC")
        df = df[df["pub"] <= cutoff]
        df = df[df["pub"] == df.groupby("t")["pub"].transform("max")]
        s = df.groupby("t")[val].mean().rename(name)
        out = s if out is None else pd.concat([out, s], axis=1)
    out = out.reset_index()
    out = out[out.t >= t0]
    return _save(pd.concat([old, out]).drop_duplicates("t", keep="last").sort_values("t"), "fc")


def efa_day(t: pd.Series) -> pd.Series:
    """Delivery day (UK date) of a UTC timestamp; the day starts at 23:00 UK time the evening before."""
    return (t.dt.tz_convert(TZ) + pd.Timedelta(hours=1)).dt.tz_localize(None).dt.normalize()


def ancillary():
    """Clearing price (£/MW/h) and cleared volume per product and window. Auction times are UTC."""
    frames = []
    for i in EAC_SUMMARY:
        frames.append(pd.read_csv(io.StringIO(get(f"{NESO}/datastore/dump/{i}", timeout=600).text)))
    df = pd.concat(frames)
    df["t"] = pd.to_datetime(df.deliveryStart, utc=True)
    df["hours"] = (pd.to_datetime(df.deliveryEnd, utc=True) - df.t).dt.total_seconds() / 3600
    df = df.rename(columns={"auctionProduct": "product", "clearingPrice": "price", "clearedVolume": "mw"})
    df = df[["t", "hours", "product", "price", "mw"]].dropna(subset=["price"])
    return _save(df.drop_duplicates(["t", "product"], keep="last").sort_values(["t", "product"]), "eac")


# ---------------------------------------------------------------- response energy from system frequency
def _curve(f, points):
    """Share of contracted MW delivered at frequency deviation |df|, linear between the published points."""
    x, y = zip(*points)
    return np.interp(f, x, y)


# Deviation from 50 Hz against share of contracted MW (NESO service terms)
CURVES = {"DC": [(0, 0), (.015, 0), (.2, .05), (.5, 1)], "DM": [(0, 0), (.015, 0), (.1, .05), (.2, 1)],
          "DR": [(0, 0), (.015, 0), (.2, 1)]}


def frequency():
    old, t0 = _old("freq", "t")
    weeks = pd.date_range(t0, _now(), freq="3D")
    def one(w):
        r = get(f"{ELEXON}/datasets/FREQ/stream", {"measurementDateTimeFrom": f"{w:%Y-%m-%dT%H:%MZ}",
                                                 "measurementDateTimeTo": f"{w + pd.Timedelta(days=3):%Y-%m-%dT%H:%MZ}"}).json()
        if not r:
            return pd.DataFrame()
        d = pd.DataFrame(r)
        d["t"] = pd.to_datetime(d.measurementTime, utc=True).dt.floor("30min")
        dev = d.frequency.astype(float) - 50
        for k, c in CURVES.items():
            d[k + "L"] = np.where(dev < 0, _curve(-dev, c), 0.0)       # low frequency: battery discharges
            d[k + "H"] = np.where(dev > 0, _curve(dev, c), 0.0)        # high frequency: battery charges
        g = d.groupby("t")[[k + s for k in CURVES for s in "LH"]].agg("mean")
        g["n"] = d.groupby("t").size()
        return g.reset_index()
    df = pd.concat([x for x in _pmap(one, weeks, 6) if len(x)])
    return _save(pd.concat([old, df]).sort_values(["t", "n"]).drop_duplicates("t", keep="last"), "freq")


# ---------------------------------------------------------------- real battery fleet
def bm_units():
    df = pd.DataFrame(get(f"{ELEXON}/reference/bmunits/all").json())
    df = df[["elexonBmUnit", "nationalGridBmUnit", "fuelType", "leadPartyName", "bmUnitType", "bmUnitName", "demandCapacity",
             "generationCapacity", "transmissionLossFactor", "gspGroupId", "gspGroupName"]]
    for c in ("demandCapacity", "generationCapacity", "transmissionLossFactor"):
        df[c] = pd.to_numeric(df[c])
    return _save(df, "bmu")


def eac_batteries():
    """Auction income per battery unit, product and month."""
    out = []
    months = pd.date_range("2024-04-01", pd.Timestamp.now().normalize(), freq="MS")
    for m in months:
        rid = EAC_UNITS[0] if m < pd.Timestamp("2025-04-01") else EAC_UNITS[1] if m < pd.Timestamp("2026-04-01") else EAC_UNITS[2]
        sql = (f'select "auctionUnit" unit,"auctionProduct" product,max("postCode") postcode,max("registeredAuctionParticipant") party,'
               f'sum("executedQuantity"*"clearingPrice") qp,sum("executedQuantity") q,max("executedQuantity") qmax from "{rid}" '
               f'where "technologyType"=\'Batteries\' and "deliveryStart">=\'{m:%Y-%m-%d}\' '
               f'and "deliveryStart"<\'{m + pd.offsets.MonthBegin(1):%Y-%m-%d}\' group by 1,2')
        r = get(f"{NESO}/api/3/action/datastore_search_sql", {"sql": sql}).json()["result"]["records"]
        d = pd.DataFrame(r)
        if len(d):
            d["month"] = m
            out.append(d)
    df = pd.concat(out)
    for c in ("qp", "q", "qmax"):
        df[c] = pd.to_numeric(df[c])
    df["hours"] = np.where(df["product"].str[:2].isin(["DC", "DM", "DR"]), 4.0, 0.5)
    df["gbp"] = df.qp * df.hours
    df["mwh"] = df.q * df.hours
    return _save(df, "eac_units")


NOT_BATTERY = {"WIND", "CCGT", "NPSHYD", "OCGT", "BIOMASS", "PS", "NUCLEAR", "COAL", "OIL"}


def fleet():
    """Half-hourly schedule and accepted balancing volume/cashflow of every storage-like unit.
    PN rows are kept for units that both import and export on the day and are not another fuel or an interconnector."""
    bmu = bm_units()
    skip = set(bmu[bmu.fuelType.isin(NOT_BATTERY) | bmu.fuelType.fillna("").str.startswith("INT")].elexonBmUnit.dropna())
    known = set(bmu[bmu.nationalGridBmUnit.isin(load("eac_units").unit)].elexonBmUnit)   # batteries by their own auction record
    supply = set(bmu[bmu.elexonBmUnit.fillna("").str.startswith("2__")].elexonBmUnit) - known
    skip = (skip | supply) - known
    folder = DATA / "fleet"
    folder.mkdir(exist_ok=True)
    last = pd.Timestamp.now().normalize() - pd.Timedelta(days=2)
    days = [d for d in pd.date_range(FLEET_START, last) if not (folder / f"{d:%Y%m%d}.parquet").exists()]
    print(f"  fleet: {len(days)} days to download", flush=True)

    def one(d):
        try:
            pn = pd.DataFrame(get(f"{ELEXON}/datasets/PN/stream", {"from": f"{d:%Y-%m-%d}T00:00Z", "to": f"{d:%Y-%m-%d}T23:30Z"}).json())
            pn = pn[pn.bmUnit.notna() & ~pn.bmUnit.isin(skip) & ~pn.bmUnit.str.startswith(("I_", "I2"), na=False)]
            t0, t1 = pd.to_datetime(pn.timeFrom, utc=True), pd.to_datetime(pn.timeTo, utc=True)
            pn["t"] = t0.dt.floor("30min")
            pn["e"] = (pn.levelFrom + pn.levelTo) / 2 * (t1 - t0).dt.total_seconds() / 3600
            pn = pn[pn.t.dt.tz_localize(None).dt.normalize() == d]
            g = pn.groupby(["bmUnit", "t"]).e.sum().unstack(0)
            both = g.columns[((g.min() < 0) & (g.max() > 0)) | g.columns.isin(known)]
            out = [g[both].stack().rename("v").reset_index().assign(kind="pn")]
            for side in ("offer", "bid"):
                r = get(f"{ELEXON}/balancing/settlement/indicative/volumes/all/{side}/{d:%Y-%m-%d}").json()["data"]
                v = pd.DataFrame([(x["bmUnit"], x["startTime"], float(x["totalVolumeAccepted"] or 0)) for x in r
                                  if x["dataType"] in ("Original", "Tagged")], columns=["bmUnit", "t", "v"])
                v = (v.groupby(["bmUnit", "t"]).v.max() if side == "offer" else v.groupby(["bmUnit", "t"]).v.min()).reset_index()
                r = get(f"{ELEXON}/balancing/settlement/indicative/cashflows/all/{side}/{d:%Y-%m-%d}").json()["data"]
                c = pd.DataFrame([(x["bmUnit"], x["startTime"], x["totalCashflow"]) for x in r], columns=["bmUnit", "t", "v"])
                for x, k in ((v, f"{side}_mwh"), (c, f"{side}_gbp")):
                    x["t"] = pd.to_datetime(x.t, utc=True)
                    x = x[x.v.fillna(0).astype(float) != 0]
                    out.append(x.assign(kind=k, v=x.v.astype(float)))
            df = pd.concat(out)
            df = df[df.bmUnit.notna() & ~df.bmUnit.isin(skip) & (df.v != 0)]
            df["v"] = df.v.astype("float32")
            df.to_parquet(folder / f"{d:%Y%m%d}.parquet", index=False)
            return 1
        except Exception as e:                                          # a missing day is retried on the next run
            print("   ", d.date(), type(e).__name__, e, flush=True)
            return 0
    t = time.time()
    n = 0
    for i in range(0, len(days), 24):
        n += sum(_pmap(one, days[i:i + 24], 8))
        print(f"    {n}/{len(days)} days, {time.time() - t:.0f}s", flush=True)


def market():
    for f in (day_ahead, market_index, system_price, gas, ancillary, forecasts):
        f()


if __name__ == "__main__":
    what = sys.argv[1:] or ["market"]
    for w in what:
        {"market": market, "frequency": frequency, "fleet": fleet, "units": eac_batteries, "eac": ancillary}[w]()
