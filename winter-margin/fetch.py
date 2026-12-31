"""Download the public data for the GB winter supply model. No key is needed.

  python fetch.py [table ...]     fill data/raw. Files that exist are only extended with new days

  lolp        loss of load probability and derated margin, every publication           Elexon LOLPDRM
  warnings    system warnings, including electricity margin notices                    Elexon SYSWARN
  surplus     operator's surplus and margin forecast, 2 to 14 days ahead                Elexon OCNMFD, OCNMFD2
  ndfd        operator's peak demand forecast, 2 to 14 days ahead                       Elexon NDFD
  units       output each unit can deliver, 2 to 14 days ahead, issued at 09:00 UTC     Elexon UOU2T14D
  fuel        generation and cable flows by half-hour                                   Elexon FUELHH
  windfor     operator's wind forecast issued by noon                                   Elexon WINDFOR
  ndf         operator's day-ahead demand forecast issued by noon                       Elexon NDF
  limits      day-ahead flow and limit of the network boundaries                        NESO day-ahead constraint flows and limits
  curtailed   accepted reductions of wind farms                                         NESO wind BMU BOA volumes
  demand      national and transmission demand, embedded wind and solar                 NESO historic demand data, Elexon INDO and ITSDO
"""
from __future__ import annotations

import io
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

RAW = Path(os.environ.get("WINTER_DATA", Path(__file__).resolve().parent / "data")) / "raw"
ELEXON, NESO = "https://data.elexon.co.uk/bmrs/api/v1", "https://api.neso.energy"
D = pd.Timedelta(days=1)
S = requests.Session()
S.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=24))


def get(url, params=None, tries=5):
    err = ""
    for k in range(tries):
        try:
            r = S.get(url, params=params, timeout=120)
            if r.status_code == 200:
                return r
            err = f"{r.status_code} {r.text[:150]}"
        except requests.RequestException as e:
            err = repr(e)[:150]
        time.sleep(1.5 * (k + 1))
    raise RuntimeError(f"{url} {params}: {err}")


def rows(ds, a, b, key="publishDateTime", **kw):
    j = get(f"{ELEXON}/datasets/{ds}", {f"{key}From": a, f"{key}To": b, **kw}).json()
    return j["data"] if isinstance(j, dict) else j


def pmap(fn, items, n=10):
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(fn, items))


def today():
    return pd.Timestamp.now(tz="UTC").tz_localize(None).floor("D")


def winter(first, last=None):
    """Days from October to March."""
    d = pd.date_range(first, last or today())
    return d[(d.month >= 10) | (d.month <= 3)]


def utc(x):
    return pd.to_datetime(x, utc=True, format="ISO8601").astype("datetime64[ns, UTC]")


def lolp(days):
    def one(d):
        x = pd.DataFrame(rows("LOLPDRM/stream", f"{d:%F}T00:00Z", f"{d:%F}T23:59Z"))
        if x.empty:
            return None
        return pd.DataFrame({"day": d, "pub": utc(x.publishTime), "t": utc(x.startTime), "lolp": x.lossOfLoadProbability.astype(float), "drm": x.deratedMargin.astype(float)})
    return pmap(one, days)


def warnings_(days):
    def one(d):
        x = pd.DataFrame(rows("SYSWARN/stream", f"{d:%F}T00:00Z", f"{d:%F}T23:59Z"))
        return None if x.empty else pd.DataFrame({"day": d, "pub": utc(x.publishTime), "kind": x.warningType, "text": x.warningText})
    return pmap(one, days)


def surplus(days):
    def one(d):
        out = []
        for ds, c in (("OCNMFD", "surplus"), ("OCNMFD2", "margin")):
            x = pd.DataFrame(rows(f"{ds}/stream", f"{d:%F}T10:00Z", f"{d:%F}T12:10Z"))
            if len(x):
                x = x.sort_values("publishTime").drop_duplicates("forecastDate", keep="last")
                out.append(pd.DataFrame({"day": d, "date": pd.to_datetime(x.forecastDate), "what": c, "mw": x[c].astype(float)}))
        return pd.concat(out) if out else None
    return pmap(one, days)


def ndfd(days):
    def one(d):
        x = pd.DataFrame(rows("NDFD", f"{d:%F}T00:00Z", f"{d:%F}T23:59Z"))
        return None if x.empty else pd.DataFrame({"day": d, "date": pd.to_datetime(x.forecastDate), "mw": x.demand.astype(float), "pub": utc(x.publishTime)})
    return pmap(one, days)


def units(days):
    def one(d):
        for h in (9, 8, 10, 7, 11, 6):
            x = pd.DataFrame(rows("UOU2T14D/stream", f"{d:%F}T{h - 1:02d}:30Z", f"{d:%F}T{h:02d}:29Z"))
            if len(x):
                x["unit"] = x.bmUnit.fillna(x.nationalGridBmUnit)
                x["lead"] = (pd.to_datetime(x.forecastDate) - d).dt.days
                x = x.sort_values("publishTime").drop_duplicates(["unit", "lead"], keep="last")
                return pd.DataFrame({"day": d, "lead": x.lead.astype("int8"), "unit": x.unit, "fuel": x.fuelType, "mw": x.outputUsable.astype("float32")})
        return None
    return pmap(one, days, 8)


def fuel(days):
    def one(d):
        x = pd.DataFrame(rows("FUELHH/stream", f"{d:%F}", f"{d:%F}", "settlementDate"))
        if x.empty:
            return None
        return pd.DataFrame({"day": d, "t": utc(x.startTime), "fuel": x.fuelType, "mw": x.generation.astype("float32")})
    return pmap(one, days)


def _issued(ds, col, days, **kw):
    """Newest values published between 03:00 and 12:10 UTC, kept as one forecast per target time."""
    def one(d):
        x = pd.DataFrame(rows(ds, f"{d:%F}T03:00Z", f"{d:%F}T12:10Z", **kw))
        if x.empty:
            return None
        x = x.sort_values("publishTime").drop_duplicates("startTime", keep="last")
        return pd.DataFrame({"day": d, "t": utc(x.startTime), "mw": x[col].astype(float)})
    return pmap(one, days)


def windfor(days):
    return _issued("WINDFOR", "generation", days)


def ndf(days):
    return _issued("NDF", "demand", days, boundary="N")


def demand(days):
    def one(d):
        out = []
        for ds, c in (("INDO", "demand"), ("ITSDO", "demand")):
            x = pd.DataFrame(rows(ds, f"{d:%F}T00:15Z", f"{d + D:%F}T00:14Z"))
            if len(x):
                out.append(pd.DataFrame({"day": d, "t": utc(x.startTime), "what": ds.lower(), "mw": x[c].astype(float)}))
        return pd.concat(out) if out else None
    return pmap(one, days)


def neso():
    """Yearly files of historic demand: national demand, embedded wind and solar with capacities."""
    parts = []
    for r in get(f"{NESO}/api/3/action/package_show", {"id": "historic-demand-data"}).json()["result"]["resources"]:
        if r["format"].upper() != "CSV":
            continue
        x = pd.read_csv(io.BytesIO(get(r["url"]).content))
        x.columns = [c.upper() for c in x.columns]
        if "ND" not in x or "SETTLEMENT_PERIOD" not in x:
            continue
        x["d"] = pd.to_datetime(x.SETTLEMENT_DATE, format="mixed", dayfirst=False)
        parts.append(x)
    x = pd.concat(parts)
    x["t"] = x.d.dt.tz_localize("Europe/London").dt.tz_convert("UTC") + pd.to_timedelta((x.SETTLEMENT_PERIOD - 1) * 30, unit="m")
    keep = ["t", "ND", "TSD", "EMBEDDED_WIND_GENERATION", "EMBEDDED_WIND_CAPACITY", "EMBEDDED_SOLAR_GENERATION", "EMBEDDED_SOLAR_CAPACITY", "PUMP_STORAGE_PUMPING"]
    x = x[keep].drop_duplicates("t", keep="last").sort_values("t")
    x.to_parquet(RAW / "neso.parquet")
    print("neso", len(x), x.t.min(), x.t.max(), flush=True)


def limits():
    """Day-ahead flow and limit of each network boundary."""
    x = pd.read_csv(io.BytesIO(get(f"{NESO}/datastore/dump/38a18ec1-9e40-465d-93fb-301e80fd1352").content))
    x.to_parquet(RAW / "constraint.parquet")
    print("constraint", len(x), flush=True)


def curtailed(first):
    """Accepted reductions of wind farms, average MW by half-hour."""
    parts = []
    for r in get(f"{NESO}/api/3/action/package_show", {"id": "wind-bmu-boa-volumes"}).json()["result"]["resources"]:
        fy = r["name"].split()[-1]
        if fy[:2] == "20" and pd.Timestamp(f"{int(fy[:4]) + 1}-04-01") > pd.Timestamp(first):
            parts.append(pd.read_csv(io.BytesIO(get(r["url"]).content), encoding="latin1"))
    b = pd.concat(parts)
    t = pd.to_datetime(b.Date, format="mixed").dt.tz_localize("Europe/London").dt.tz_convert("UTC") + pd.to_timedelta((b.Settlement_Period - 1) * 30, unit="m")
    v = (-pd.to_numeric(b.BOA_Volume, errors="coerce").clip(upper=0)).groupby(t.astype("datetime64[ns, UTC]")).sum()
    v = v[v.index >= pd.Timestamp(first, tz="UTC")]
    pd.DataFrame({"t": v.index, "v": v.values}).to_parquet(RAW / "curtailed.parquet")
    print("curtailed", len(v), v.index.max(), flush=True)


TABLES = {"lolp": (lolp, "2016-10-01"), "warnings": (warnings_, "2016-10-01"), "surplus": (surplus, "2021-10-01"), "ndfd": (ndfd, "2021-10-01"),
          "units": (units, "2021-06-01"), "fuel": (fuel, "2016-10-01"), "windfor": (windfor, "2021-10-01"), "ndf": (ndf, "2021-10-01"), "demand": (demand, "2021-10-01")}


def update(name, first=None, fresh=2, every=False):
    """Add the days that are missing. The newest days are always read again."""
    RAW.mkdir(parents=True, exist_ok=True)
    if name in ("neso", "limits"):
        return {"neso": neso, "limits": limits}[name]()
    if name == "curtailed":
        return curtailed(first or "2021-10-01")
    fn, start = TABLES[name]
    f, clock = RAW / f"{name}.parquet", time.time()
    days, old = (pd.date_range(first, today()) if every else winter(first or start)), None
    if f.exists():
        old = pd.read_parquet(f)
        have = set(old.day.unique())
        days = days[[d not in have or d >= today() - fresh * D for d in days]]
        old = old[~old.day.isin(days)]
    bad = []

    def safe(d):
        try:
            return fn([d])[0]
        except Exception as e:
            bad.append(f"{d:%F} {e!r}"[:160])
    new = [x for x in pmap(safe, days, 12) if x is not None and len(x)]
    x = pd.concat(([old] if old is not None and len(old) else []) + new, ignore_index=True)
    x.sort_values("day", kind="stable").to_parquet(f)
    print(f"{name:<9}{len(x):>12,} rows, {x.day.nunique()} days, {x.day.min():%F} to {x.day.max():%F}, {time.time() - clock:.0f} s, failed {len(bad)}", *bad[:3], flush=True)


if __name__ == "__main__":
    for n in sys.argv[1:] or [*TABLES, "limits", "curtailed", "neso"]:
        update(n)
