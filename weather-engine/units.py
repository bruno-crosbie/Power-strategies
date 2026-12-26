"""Output declared by every wind farm in farms.py (Elexon physical notifications), MW. Cached by month in data/declared."""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

import market
from farms import FARMS, UNITS

OUT = market.DATA / "declared"
B = "https://data.elexon.co.uk/bmrs/api/v1"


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
    OUT.mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp.now().normalize()

    def month(m):
        f = OUT / f"{m:%Y-%m}.parquet"
        if f.exists() and f.stat().st_mtime > (m + pd.offsets.MonthEnd(0) + pd.Timedelta(days=2)).timestamp():        # saved after the month had ended
            return
        x = _declared(m, min(m + pd.offsets.MonthEnd(0), now)).reindex(columns=list(FARMS))
        x.astype("f4").to_parquet(f)
        print("declared", f"{m:%Y-%m}", len(x), flush=True)
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(month, pd.date_range(first, now, freq="MS")))


def declared():
    d = pd.concat([pd.read_parquet(f) for f in sorted(OUT.glob("*.parquet"))])
    return d[~d.index.duplicated()].groupby(lambda t: t.floor("h")).mean()


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "2021-01-01"
    update_declared(a)
