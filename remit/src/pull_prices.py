"""Pull Elexon MID (APXMIDP) half-hourly prices in 7-day windows and system prices per day."""
import json, time, datetime as dt, urllib.request, concurrent.futures as cf
import pandas as pd
OUT = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/prices/"
B = "https://data.elexon.co.uk/bmrs/api/v1"
def get(url):
    for a in range(5):
        try:
            with urllib.request.urlopen(url, timeout=120) as r: return json.load(r)["data"]
        except Exception as e: time.sleep(3*(a+1)); err=e
    raise RuntimeError(f"{url}: {err}")
import sys, os
today = dt.date.today()
start = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date(2020, 12, 1)
def merge(new, f, keys):
    if os.path.exists(f) and len(sys.argv) > 1:
        new = pd.concat([pd.read_parquet(f), new])
    return new.drop_duplicates(keys, keep="last")
wk = [start + dt.timedelta(7*i) for i in range(((today - start).days)//7 + 1)]
with cf.ThreadPoolExecutor(4) as ex:
    mid = [r for rs in ex.map(lambda d: get(f"{B}/balancing/pricing/market-index?from={d}T00:00Z&to={d+dt.timedelta(7)}T00:00Z&dataProviders=APXMIDP&format=json"), wk) for r in rs]
m = merge(pd.DataFrame(mid), OUT+"mid_apx.parquet", ["settlementDate","settlementPeriod"]).sort_values("startTime")
m.to_parquet(OUT+"mid_apx.parquet", index=False); print("MID", len(m), m.startTime.min(), m.startTime.max(), flush=True)
days = [start + dt.timedelta(i) for i in range((today - start).days + 1)]
with cf.ThreadPoolExecutor(4) as ex:
    sp = [r for rs in ex.map(lambda d: get(f"{B}/balancing/settlement/system-prices/{d}?format=json"), days) for r in rs]
s = merge(pd.DataFrame(sp), OUT+"system_prices.parquet", ["settlementDate","settlementPeriod"]); s.to_parquet(OUT+"system_prices.parquet", index=False); print("SSP", len(s), s.columns.tolist())
