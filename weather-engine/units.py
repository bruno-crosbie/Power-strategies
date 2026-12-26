"""Half-hourly metered output (Elexon B1610) and accepted reductions (DISPTAV) of every wind farm in farms.py, MW. Cached by month in data/units."""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

import market
from farms import FARMS, UNITS

OUT = market.DATA / "units"
B = "https://data.elexon.co.uk/bmrs/api/v1"


def _meter(a, b):
    ids, parts = list(UNITS), []
    for k in range(0, len(ids), 25):
        q = "&".join(f"bmUnit={u}" for u in ids[k:k + 25])
        r = market.get(f"{B}/datasets/B1610/stream?settlementDateFrom={a:%F}&settlementDateTo={b + pd.Timedelta(days=1):%F}&{q}").json()
        parts.append(pd.DataFrame(r, columns=["bmUnit", "settlementDate", "settlementPeriod", "quantity"]))
    d = pd.concat(parts)
    d["t"] = pd.to_datetime(d.settlementDate).dt.tz_localize(market.UK).dt.tz_convert("UTC") + pd.to_timedelta((d.settlementPeriod - 1) * 30, unit="min")
    d["farm"] = d.bmUnit.map(UNITS)
    return d.drop_duplicates(["bmUnit", "t"], keep="last").groupby(["t", "farm"]).quantity.sum().unstack() * 2


def _cut(day):
    r = market.get(f"{B}/balancing/settlement/indicative/volumes/all/bid/{day:%F}").json()["data"]
    d = pd.DataFrame([(x["startTime"], UNITS[x["bmUnit"]], x["totalVolumeAccepted"]) for x in r if x["bmUnit"] in UNITS and x["dataType"] == "Original"], columns=["t", "farm", "v"])
    return d.assign(t=pd.to_datetime(d.t, utc=True)).groupby(["t", "farm"]).v.sum().unstack() * -2


def update(first, workers=6):
    OUT.mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp.now().normalize()

    def month(m):
        f, end = OUT / f"{m:%Y-%m}.parquet", min(m + pd.offsets.MonthEnd(0), now)
        if f.exists() and m < now - pd.Timedelta(days=50):
            return
        y = _meter(m, end).reindex(columns=list(FARMS))
        c = pd.concat([_cut(d) for d in pd.date_range(m, end)]).reindex(columns=list(FARMS)).reindex(y.index).fillna(0)
        pd.concat({"meter": y, "cut": c}, axis=1).astype("f4").to_parquet(f)
        print(f"{m:%Y-%m}", len(y), flush=True)
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(month, pd.date_range(first, now, freq="MS")))


def _declared(a, b):
    """Each farm's own declared output (final physical notification, public one hour before the half-hour starts), MW per half-hour."""
    ids, parts = list(UNITS), []
    for k in range(0, len(ids), 25):
        for d in pd.date_range(a, b, freq="7D"):
            e = min(d + pd.Timedelta(days=7), b + pd.Timedelta(days=1))
            q = "&".join(f"bmUnit={u}" for u in ids[k:k + 25])
            r = market.get(f"{B}/datasets/PN/stream?from={d:%F}T00:00Z&to={e:%F}T00:00Z&{q}").json()
            parts.append(pd.DataFrame(r, columns=["bmUnit", "settlementDate", "settlementPeriod", "timeFrom", "timeTo", "levelFrom", "levelTo"]))
    d = pd.concat(parts).drop_duplicates()
    d["farm"], f, t = d.bmUnit.map(UNITS), pd.to_datetime(d.timeFrom, utc=True), pd.to_datetime(d.timeTo, utc=True)
    d["t"], d["mwh"] = f.dt.floor("30min"), (d.levelFrom + d.levelTo) / 2 * ((t - f).dt.total_seconds() / 1800)
    return d.groupby(["t", "farm"]).mwh.sum().unstack()


def update_declared(first, workers=4):
    out = OUT.parent / "declared"
    out.mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp.now().normalize()

    def month(m):
        f = out / f"{m:%Y-%m}.parquet"
        if f.exists() and m < now - pd.Timedelta(days=50):
            return
        x = _declared(m, min(m + pd.offsets.MonthEnd(0), now)).reindex(columns=list(FARMS))
        x.astype("f4").to_parquet(f)
        print("declared", f"{m:%Y-%m}", len(x), flush=True)
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(month, pd.date_range(first, now, freq="MS")))


def declared():
    d = pd.concat([pd.read_parquet(f) for f in sorted((OUT.parent / "declared").glob("*.parquet"))])
    return d[~d.index.duplicated()].groupby(lambda t: t.floor("h")).mean()


def load():
    """Hourly output before reductions, MW, hour x farm. NaN where a farm has no meter reading."""
    d = pd.concat([pd.read_parquet(f) for f in sorted(OUT.glob("*.parquet"))])
    y = d["meter"] + d["cut"].clip(lower=0)
    return y.groupby(y.index.floor("h")).mean()


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "2021-01-01"
    update(a)
    update_declared(a)
