"""Inputs of the UK gas balance that do not come from National Gas: daily gas price (ONS), half-hourly gas-fired output and wind (Elexon FUELHH),
daily GB temperature (Elexon TEMP), half-hourly power price (Elexon MID).    python fetch_power.py [table ...]"""
import sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "gb-model"))
import fetch as gb
RAW = ROOT / "data" / "raw"


def temperature(t0):
    def one(a):
        return gb.get(f"{gb.ELEXON}/datasets/TEMP", {"publishDateTimeFrom": f"{a:%F}T00:00Z", "publishDateTimeTo": f"{a + 7 * gb.D:%F}T00:00Z"}).json()["data"]
    x = pd.DataFrame(sum(gb.pmap(one, pd.date_range(t0, gb.today(), freq="7D")), []))
    x["day"] = pd.to_datetime(x.measurementDate)
    return x.sort_values("publishTime").drop_duplicates("day", keep="last").set_index("day").sort_index()


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    t0 = pd.Timestamp("2021-01-01", tz="UTC")
    only = sys.argv[1:]
    for name, fn in [("sap", gb.gas), ("fuel", gb.fuel), ("temp", temperature), ("mid", gb.mid)]:
        if only and name not in only:
            continue
        x = fn(t0); x.to_parquet(RAW / f"{name}.parquet"); print(name, x.shape); print(x.tail(2))
