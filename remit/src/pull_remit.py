"""Pull full REMIT messages from Elexon Insights, one day per request, saved as monthly parquet."""
import json, sys, time, datetime as dt, concurrent.futures as cf, urllib.request
import pandas as pd
from pathlib import Path
OUT = Path(__import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/remit_raw/")
URL = "https://data.elexon.co.uk/bmrs/api/v1/datasets/REMIT?publishDateTimeFrom={a}T00:00Z&publishDateTimeTo={b}T00:00Z&format=json"
KEEP = ["mrid","revisionNumber","publishTime","createdTime","messageType","messageHeading","eventType",
        "unavailabilityType","participantId","assetId","assetType","affectedUnit","affectedArea","biddingZone",
        "fuelType","normalCapacity","availableCapacity","unavailableCapacity","eventStatus","eventStartTime",
        "eventEndTime","cause","relatedInformation","outageProfile"]
def day(d):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(URL.format(a=d, b=d + dt.timedelta(days=1)), timeout=120) as r:
                rows = json.load(r)["data"]
            for x in rows:
                x["outageProfile"] = json.dumps(x.get("outageProfile") or [])
            return [{k: x.get(k) for k in KEEP} for x in rows]
        except Exception as e:
            time.sleep(3 * (attempt + 1)); err = e
    raise RuntimeError(f"{d}: {err}")
def month(y, m):
    f = OUT / f"remit_{y}-{m:02d}.parquet"
    start = dt.date(y, m, 1); end = (start + dt.timedelta(days=32)).replace(day=1)
    today = dt.date.today()
    if f.exists() and end <= today - dt.timedelta(days=2): return f"{f.name} exists"
    days = [start + dt.timedelta(i) for i in range((min(end, today + dt.timedelta(1)) - start).days)]
    with cf.ThreadPoolExecutor(4) as ex:
        rows = [r for rs in ex.map(day, days) for r in rs]
    pd.DataFrame(rows).to_parquet(f, index=False)
    return f"{f.name} {len(rows)}"
if __name__ == "__main__":
    y0, y1 = int(sys.argv[1]), int(sys.argv[2])
    for y in range(y0, y1 + 1):
        for m in range(1, 13):
            if dt.date(y, m, 1) > dt.date.today(): break
            print(month(y, m), flush=True)
