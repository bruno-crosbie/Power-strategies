"""Download the UK gas system data published by National Gas. No key is needed. The API keeps about five years, so the cache is worth saving.

  daily.parquet      latest value of each daily series: entry points, offtakes, power stations, storage, LNG tanks, weather, forecasts, prices
  vintages.parquet   every published version of the series that are revised through the day: demand forecast, expected supply, linepack, hourly SAP

  python fetch.py [YYYY-MM-DD]      first gas day (default: everything available)
"""
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

API = "https://api.nationalgas.com/operationaldata/v1/publications"
RAW = Path(__file__).resolve().parent / "data" / "raw"
START = "2021-12-27"
PAUSE = 3.5
s = requests.Session()
s.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=8))

GROUPS = [r"^Supplies/Daily Actuals \(Physical\)(/Biomethane)?/Energy$", r"^Supplies/(Supply Summary|Forecast|Physical)$", r"^Demand/Exit Point Actuals$",
          r"^Demand/Exit Point Actuals/(NTS Power Station|Industrial Offtake|Interconnector|Storage and LNG)/Energy$", r"^Demand/NTS (Forecast|Actual|Seasonal Demand)$",
          r"^Demand/LDZ Actual/(NDM|DM)$", r"^Demand/Supplementary Information/(Seasonal Weather|Peak Day Demand)$", r"^Storage/", r"^LNG/", r"^Linepack/(Closing|Opening|Minimum)",
          r"^Weather/", r"^Price/(SAP|SMP Buy|SMP Sell)$", r"^Notices/(GDW|GBN)$"]
VINTAGES = {"PUBOB47": "sap", "PUBOB48": "smp_buy", "PUBOB49": "smp_sell", "PUBOB623": "demand_forecast", "PUBOB28": "demand_forecast_hourly", "PUBOB19": "supply_forecast",
            "PUBOB2042": "supply_physical", "PUBOB30": "pclp1", "PUBOB31": "pclp2", "PUBOB690": "demand_forecast_d1", "PUBOBJ508": "temp_forecast_d1", "PUBOBJ507": "temp_forecast_d"}


def catalogue():
    out = []

    def walk(x, p):
        if isinstance(x, list):
            for v in x:
                walk(v, p)
        elif isinstance(x, dict):
            if "publicationId" in x:
                out.append({"id": x["publicationId"], "group": p.strip("/"), "name": " ".join(x["name"].split()), "unit": x.get("unitOfMeasure")})
            else:
                for v in x.values():
                    walk(v, p + "/" + str(x.get("name") or ""))
    walk(s.get(f"{API}/catalogue", timeout=120).json(), "")
    return pd.DataFrame(out).drop_duplicates("id")


def post(job):
    ids, a, b, latest = job
    for k in range(12):
        try:
            r = s.post(f"{API}/gasday", data=json.dumps({"fromDate": a, "toDate": b, "publicationIds": ids, "latestValue": latest}),
                       headers={"Content-Type": "application/json"}, timeout=180)
            if r.status_code == 200:
                return [(p["publicationId"], v["applicableFor"], v["value"], v["generatedTimeStamp"], v["applicableAt"]) for p in r.json() for v in p["publications"]]
        except (requests.RequestException, ValueError):
            pass
        if "r" in dir() and r.status_code == 429:
            print("limit reached, waiting", pd.Timestamp.now().strftime("%H:%M:%S"), flush=True)
            time.sleep(25)
        elif "r" in dir() and r.status_code == 400:
            break
        else:
            time.sleep(3)
    raise RuntimeError(f"failed: {a} {b} {ids[:3]} {r.status_code if 'r' in dir() else ''} {r.text[:200] if 'r' in dir() else ''}")


def pull(ids, days, step, latest, size):
    """The site blocks callers for a while above its request limit, so requests go one at a time with a pause. Finished pieces are kept, so a stopped run resumes."""
    tmp = RAW / "pieces"
    tmp.mkdir(exist_ok=True)
    parts = []
    for a in pd.date_range(days[0], days[1], freq=f"{step}D"):
        b = min(a + pd.Timedelta(days=step - 1), days[1])
        for i in range(0, len(ids), size):
            f = tmp / f"{latest}_{a:%Y%m%d}_{b:%Y%m%d}_{i}_{size}_{len(ids)}.parquet"
            if not f.exists():
                x = pd.DataFrame(post((ids[i:i + size], f"{a:%F}", f"{b:%F}", latest)), columns=["id", "day", "value", "published", "at"])
                x["day"] = pd.to_datetime(x.day)
                for c in ("published", "at"):
                    x[c] = pd.to_datetime(x[c], utc=True, format="ISO8601")
                x["value"] = pd.to_numeric(x.value, errors="coerce")
                x.dropna(subset=["value"]).to_parquet(f)
                time.sleep(PAUSE)
            parts.append(f)
    return pd.concat([pd.read_parquet(f) for f in parts])


def merge(name, new, keys):
    f = RAW / name
    if f.exists():
        new = pd.concat([pd.read_parquet(f), new])
    new = new.sort_values("published").drop_duplicates(keys, keep="last").sort_values(keys).reset_index(drop=True)
    new.to_parquet(f)
    print(name, len(new), new.day.min().date(), new.day.max().date(), new.id.nunique(), "series")


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    days = pd.Timestamp(sys.argv[1] if len(sys.argv) > 1 else START), pd.Timestamp.now().normalize() + pd.Timedelta(days=1)
    c = catalogue()
    c = c[c.group.apply(lambda g: any(re.search(p, g) for p in GROUPS))]
    c = c[~c.name.str.contains("_test")]
    if "all" not in sys.argv:                 # restatements and the weather index forecast for the day in progress are only needed for the archive
        c = c[~c.name.str.contains(r"M\+15|LDZ\(\w+\), D$") & ~(c.group.str.contains("LDZ Actual") & c.name.str.contains(r"D\+6"))]
    c.to_csv(RAW / "catalogue.csv", index=False)
    t = time.time()
    merge("daily.parquet", pull(list(c.id), days, 90, "Y", 25), ["id", "day"])
    print(f"{time.time() - t:.0f} s")
    vin = [k for k in VINTAGES if k not in ("PUBOB28", "PUBOB31", "PUBOB2042", "PUBOBJ507")] + sorted(c[c.name.str.contains(r"Forecast, LDZ\(\w+\), D-1")].id)
    merge("vintages.parquet", pull(vin, days, 30, "N", 7), ["id", "day", "at"])
    print(f"{time.time() - t:.0f} s")
