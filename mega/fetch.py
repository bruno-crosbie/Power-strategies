"""Downloads for the combined strategy. Folder: MEGA_DATA (default mega/data, not committed). Free sources, no key.

  python fetch.py new     Elexon and NESO, September 2021 on
  python fetch.py old     Elexon, March 2016 to September 2020 (auction prices and demand forecasts: see old_inputs.py)
  python fetch.py final   latest settlement run of the system price
"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
os.environ.setdefault("DESK_UNLOCK", "lead")
import pandas as pd
import auction as S, desk

DATA = os.environ.get("MEGA_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
BVP = S.ELX + "market-reports/best-view-prices/stream?fromDate={:%Y-%m-%d}&toDate={:%Y-%m-%d}"


def final_half_hours(a, b):
    """Latest settlement run by half-hour (UTC)."""
    def one(m):
        d = json.loads(desk.get(BVP.format(m, min(m + pd.offsets.MonthEnd(0), pd.Timestamp(b))), region="gb"))
        return pd.DataFrame(d)[["settlementDate", "settlementPeriod", "systemSellPrice"]] if d else None
    with ThreadPoolExecutor(4) as ex:
        d = pd.concat([x for x in ex.map(one, pd.date_range(pd.Timestamp(a).replace(day=1), b, freq="MS")) if x is not None])
    t = pd.DatetimeIndex(pd.to_datetime(d.settlementDate)).tz_localize(S.UK).tz_convert("UTC").tz_localize(None) + pd.to_timedelta((d.settlementPeriod.astype(int) - 1) * 30, unit="min")
    s = pd.Series(d.systemSellPrice.to_numpy(float), pd.DatetimeIndex(t), name="sipf")
    return s[~s.index.duplicated()].sort_index()


if __name__ == "__main__":
    w = sys.argv[1]
    last = pd.Timestamp.now().normalize() - pd.Timedelta(days=2)
    if w == "new":
        S.fetch("2021-09-01", last, f"{DATA}/new")
    elif w == "old":
        S.SOURCES = {k: S.SOURCES[k] for k in ("mid", "sip", "fuel", "wind")}
        S.fetch("2016-03-01", "2020-12-31", f"{DATA}/old")
    else:
        pd.concat([final_half_hours("2016-09-01", "2020-12-31"), final_half_hours("2021-09-01", last)]).to_frame().to_parquet(f"{DATA}/final.parquet")
