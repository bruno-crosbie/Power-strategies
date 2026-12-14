"""Pull Elexon forecast datasets with their publish times (as issued): WINDFOR, NDF (national boundary only), OCNMFD."""
import json, time, datetime as dt, urllib.request
import pandas as pd
OUT = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/forecasts/"
B = "https://data.elexon.co.uk/bmrs/api/v1/datasets/{ds}/stream?publishDateTimeFrom={a}T00:00Z&publishDateTimeTo={b}T00:00Z"
def get(u):
    for i in range(5):
        try:
            with urllib.request.urlopen(u, timeout=300) as r: return json.load(r)
        except Exception as e: time.sleep(5*(i+1)); err = e
    raise RuntimeError(f"{u}: {err}")
import sys, os
months = pd.date_range(sys.argv[1] if len(sys.argv) > 1 else "2020-12-01", dt.date.today() + dt.timedelta(days=31), freq="MS").date
for ds in ["WINDFOR", "OCNMFD", "NDF"]:
    parts = []
    for a, b in zip(months[:-1], months[1:]):
        rows = get(B.format(ds=ds, a=a, b=b))
        df = pd.DataFrame(rows)
        if ds == "NDF" and len(df): df = df[df.boundary == "N"]
        parts.append(df)
    df = pd.concat(parts)
    f = OUT + f"{ds.lower()}.parquet"
    if len(sys.argv) > 1 and os.path.exists(f): df = pd.concat([pd.read_parquet(f), df])
    df = df.drop_duplicates()
    df.to_parquet(OUT + f"{ds.lower()}.parquet", index=False)
    print(ds, len(df), df.publishTime.min(), df.publishTime.max(), flush=True)
