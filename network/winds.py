"""Wind speed forecasts as issued 1 to 7 days earlier at 13 points over the Scottish wind fleet (Open-Meteo previous runs archive).

previous_dayK is the run made K days before the 6-hour block that holds the hour, so for a forecast made in the morning of day D-n the value K = n + 1 is used."""
from __future__ import annotations

import sys
import time

import pandas as pd
import requests

from fetch import DATA

SITES = {   # name: (lat, lon, zone)
    "Shetland": (60.25, -1.27, 0), "Caithness": (58.45, -3.6, 0), "Moray Firth": (58.15, -2.8, 0), "Central Highlands": (57.2, -4.4, 0), "Aberdeenshire": (57.4, -2.9, 0),
    "Seagreen": (56.6, -1.75, 1), "Perthshire": (56.57, -3.85, 1), "Argyll": (56.0, -5.3, 2), "Forth offshore": (56.35, -2.2, 3), "Whitelee": (55.68, -4.27, 3), "Clyde": (55.46, -3.65, 3),
    "Galloway": (55.1, -4.6, 3), "Borders": (55.85, -2.6, 3)}
MODELS = {"ecmwf_ifs025": "wind_speed_100m", "gfs_global": "wind_speed_80m", "icon_global": "wind_speed_120m"}
API = "https://previous-runs-api.open-meteo.com/v1/forecast"


def pull(model, a, b, days=range(2, 8), **kw):
    v = MODELS[model]
    names = [f"{v}_previous_day{k}" for k in days]
    p = dict(latitude=",".join(str(s[0]) for s in SITES.values()), longitude=",".join(str(s[1]) for s in SITES.values()), hourly=",".join(names), models=model,
             start_date=a, end_date=b, wind_speed_unit="ms", timezone="UTC", **kw)
    for k in range(6):
        try:
            r = requests.get(API, params=p, timeout=180)
            if r.status_code == 200:
                break
            err = f"{r.status_code} {r.text[:200]}"
        except requests.RequestException as e:
            err = repr(e)[:200]
        time.sleep(15 * (k + 1))
    else:
        raise RuntimeError(err)
    out = []
    for s, j in zip(SITES, r.json()):
        h = pd.DataFrame(j["hourly"]).set_index("time")
        h.columns = pd.MultiIndex.from_product([[s], days])
        out.append(h)
    d = pd.concat(out, axis=1)
    d.index = pd.to_datetime(d.index, utc=True)
    return d


if __name__ == "__main__":
    (DATA / "wind").mkdir(parents=True, exist_ok=True)
    first, last = sys.argv[1], sys.argv[2]
    for m in MODELS:
        for q in pd.date_range(first, last, freq="QS"):
            f = DATA / "wind" / f"{m}_{q:%Y-%m}.parquet"
            if not f.exists():
                e = min(q + pd.offsets.QuarterEnd(0), pd.Timestamp(last))
                d = pull(m, f"{q:%F}", f"{e:%F}")
                d.columns = [f"{a}|{b}" for a, b in d.columns]
                d.astype("float32").to_parquet(f)
                print(m, f"{q:%F}", len(d), round(float(d.isna().mean().mean()), 3), flush=True)
