"""Downloads for the live solar check. Run once: python data.py  (writes to data/, git-ignored).

Satellite sunlight  Open-Meteo satellite API, EUMETSAT CM SAF SARAH-3, hourly mean W/m2 (value stamped at hour end, UTC).
Solar forecast      NESO embedded solar forecast archive, with the time each forecast was issued.
Solar output        NESO historic demand data (estimate of embedded solar, revised after the event).
Prices              Elexon market index (within-day), Elexon system price, N2EX day-ahead (NESO).
"""
from __future__ import annotations

import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

DATA = Path(__file__).resolve().parent / "data"
NESO = "https://api.neso.energy"
ELEXON = "https://data.elexon.co.uk/bmrs/api/v1"
SAT = "https://satellite-api.open-meteo.com/v1/archive"
START, END = "2024-01-01", "2026-12-20"
LONDON = "Europe/London"

# 18 places spread over the areas with most solar. The weights are fitted, not assumed.
POINTS = {
    "Cornwall": (50.35, -4.9), "Devon": (50.8, -3.6), "Somerset": (51.1, -2.8), "Dorset": (50.8, -2.2),
    "Hampshire": (51.1, -1.3), "Wiltshire": (51.5, -1.9), "Oxfordshire": (51.75, -1.3), "Kent": (51.2, 0.8),
    "Essex": (51.8, 0.6), "Suffolk": (52.2, 1.0), "Norfolk": (52.7, 0.9), "Cambridgeshire": (52.4, 0.0),
    "Lincolnshire": (53.1, -0.3), "East Midlands": (52.8, -1.2), "West Midlands": (52.4, -2.3),
    "South Wales": (51.6, -3.4), "Yorkshire": (53.8, -1.2), "Lancashire": (53.7, -2.7),
}


def get(url, **params):
    for _ in range(4):
        r = requests.get(url, params=params, timeout=110)
        if r.ok:
            return r
    r.raise_for_status()


def resources(package):
    return {x["name"]: x for x in get(f"{NESO}/api/3/action/package_show", id=package).json()["result"]["resources"]}


def satellite(model="eumetsat_sarah3", start=START, name="satellite"):
    lat, lon = zip(*POINTS.values())
    js = get(SAT, latitude=",".join(map(str, lat)), longitude=",".join(map(str, lon)), start_date=start,
             end_date=END, hourly="shortwave_radiation", models=model).json()
    out = pd.DataFrame({p: x["hourly"]["shortwave_radiation"] for p, x in zip(POINTS, js)},
                       index=pd.to_datetime(js[0]["hourly"]["time"], utc=True))
    out.to_pickle(DATA / f"{name}.pkl")
    return out


def _tidy(d):
    """period start (UTC), forecast MW, capacity MW, issue time."""
    end = pd.to_datetime(d.DATE_GMT.astype(str).str[:10] + " " + d.TIME_GMT.astype(str).str[:5], utc=True)
    out = pd.DataFrame({"t": end - pd.Timedelta(minutes=30),            # TIME_GMT is the end of the half-hour
                        "f": pd.to_numeric(d.EMBEDDED_SOLAR_FORECAST, errors="coerce"),
                        "cap": pd.to_numeric(d.EMBEDDED_SOLAR_CAPACITY, errors="coerce"),
                        "issued": pd.to_datetime(d.Forecast_Datetime.astype(str).str[:19], utc=True)})
    lead = out.t - out.issued
    return out[(lead < pd.Timedelta(hours=36)) & (lead > pd.Timedelta(hours=-6)) & out.issued.dt.hour.between(7, 10)
               & out.t.dt.hour.between(6, 18)].dropna()


def forecasts():
    res = resources("embedded-wind-and-solar-forecasts")
    parts = []
    for y in (2024, 2025):                                               # yearly files, ~0.5 GB each
        url = res[f"Embedded Solar and Wind Forecast Archive {y}"]["url"]
        raw = DATA / f"embedded_{y}.csv"
        if not raw.exists():
            raw.write_bytes(get(url).content)
        use = ["DATE_GMT", "TIME_GMT", "EMBEDDED_SOLAR_FORECAST", "EMBEDDED_SOLAR_CAPACITY", "Forecast_Datetime"]
        parts += [_tidy(c) for c in pd.read_csv(raw, usecols=use, dtype=str, chunksize=2_000_000)]
    rid = res["Embedded Solar and Wind Forecast Archive 2026"]["id"]

    def chunk(a):                                                        # this year is a database table
        b = a + pd.Timedelta(days=10)
        sql = (f'SELECT "DATE_GMT","TIME_GMT","EMBEDDED_SOLAR_FORECAST","EMBEDDED_SOLAR_CAPACITY","Forecast_Datetime" FROM "{rid}" '
               f"WHERE \"Forecast_Datetime\">='{a:%Y-%m-%d}' AND \"Forecast_Datetime\"<'{b:%Y-%m-%d}' "
               f'AND "DATE_GMT"<"Forecast_Datetime"+INTERVAL \'36 hours\' '
               f"AND \"TIME_GMT\">='06:00:00' AND \"TIME_GMT\"<='19:00:00'")
        got = get(f"{NESO}/api/3/action/datastore_search_sql", sql=sql).json()["result"]["records"]
        assert len(got) < 32000, "row limit reached"
        return _tidy(pd.DataFrame(got)) if got else None

    with ThreadPoolExecutor(3) as ex:
        parts += [x for x in ex.map(chunk, pd.date_range("2026-01-01", END, freq="10D")) if x is not None]
    out = pd.concat(parts, ignore_index=True)
    out.to_pickle(DATA / "forecasts.pkl")
    return out


def outturn():
    res, parts = resources("historic-demand-data"), []
    for y in (2024, 2025, 2026):
        x = pd.read_csv(io.StringIO(get(res[f"Historic Demand Data {y}"]["url"]).text))
        if "FORECAST_ACTUAL_INDICATOR" in x:
            x = x[x.FORECAST_ACTUAL_INDICATOR == "A"]
        day = pd.to_datetime(x.SETTLEMENT_DATE, format="mixed", dayfirst=not str(x.SETTLEMENT_DATE.iloc[0])[:4].isdigit())
        t = day.dt.tz_localize(LONDON).dt.tz_convert("UTC") + pd.to_timedelta((x.SETTLEMENT_PERIOD - 1) * 30, unit="m")
        parts.append(pd.DataFrame({"t": t, "out": x.EMBEDDED_SOLAR_GENERATION, "out_cap": x.EMBEDDED_SOLAR_CAPACITY}))
    out = pd.concat(parts).drop_duplicates("t").set_index("t").sort_index()
    out.to_pickle(DATA / "outturn.pkl")
    return out


def prices():
    weeks = pd.date_range(START, END, freq="7D")
    days = pd.date_range(START, END, freq="D")

    def mid(a):
        b = min(a + pd.Timedelta(days=7), pd.Timestamp(END))
        return get(f"{ELEXON}/datasets/MID", **{"from": f"{a:%Y-%m-%d}T00:00Z", "to": f"{b:%Y-%m-%d}T00:00Z",
                                               "dataProviders": "APXMIDP"}).json()["data"]

    def sip(d):
        return get(f"{ELEXON}/balancing/settlement/system-prices/{d:%Y-%m-%d}").json()["data"]

    with ThreadPoolExecutor(8) as ex:
        m = pd.DataFrame(sum(ex.map(mid, weeks), []))
        s = pd.DataFrame(sum(ex.map(sip, days), []))
    m = m[m.volume > 0].drop_duplicates("startTime")
    m.index = pd.to_datetime(m.startTime, utc=True)
    s = s.drop_duplicates("startTime"); s.index = pd.to_datetime(s.startTime, utc=True)
    rid = "4f27eea5-7038-4f73-9740-e3e4ad47c26a"
    d = pd.read_csv(io.StringIO(get(f"{NESO}/datastore/dump/{rid}").text))
    d.index = pd.to_datetime(d.Date.astype(str).str[:10] + " " + d["Delivery Period"].str[:5], utc=True)
    da = d[~d.index.duplicated()].Price.astype(float)
    out = pd.DataFrame({"mid": m.price.astype(float), "sip": s.systemSellPrice.astype(float)}).sort_index()
    out["da"] = da.reindex(out.index.floor("h")).values
    out.to_pickle(DATA / "prices.pkl")
    return out


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    jobs = {"satellite": satellite, "live": lambda: satellite("satellite_radiation_seamless", "2026-01-01", "satellite_live"),
            "forecasts": forecasts, "outturn": outturn, "prices": prices}
    for k in sys.argv[1:] or jobs:
        x = jobs[k]()
        print(k, x.shape, x.index.min(), x.index.max())
