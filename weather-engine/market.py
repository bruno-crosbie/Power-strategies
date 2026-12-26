"""Outturn, published operator forecasts with their publish times, and prices. All sources are free and need no key.

  Metered wind (FUELHH), national demand (INDO), wind and demand forecasts at every vintage (WINDFOR, NDF),
  market index and system prices                                          Elexon Insights API
  Accepted reductions of wind farms, wind capacity, N2EX day-ahead price,
  embedded solar forecasts with issue times                               NESO Data Portal
  Solar output and capacity                                               Sheffield Solar PV_Live

  python market.py [first day]      update the cache in data/power and write data/hourly.parquet and data/half_hourly.parquet
"""
from __future__ import annotations

import io
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

DATA = Path(__file__).resolve().parent / "data"
POW = DATA / "power"
ELEXON, NESO = "https://data.elexon.co.uk/bmrs/api/v1", "https://api.neso.energy"
UK = "Europe/London"
START = "2020-12-20"
_s = requests.Session()
_s.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=16))
H = pd.Timedelta(hours=1)
D = pd.Timedelta(days=1)


def get(url, params=None, retries=5):
    for a in range(retries):
        try:
            r = _s.get(url, params=params, timeout=180)
            if r.status_code == 200:
                return r
        except requests.RequestException:
            pass
        time.sleep(2 * (a + 1))
    raise RuntimeError(f"download failed: {url} {params}")


def _pmap(fn, items, n=6):
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(fn, items))


def _utc(x):
    return pd.to_datetime(x, utc=True).astype("datetime64[ns, UTC]")


def _update(name, keys, fetch, start, overlap=4):
    """Keep cached rows older than `overlap` days and fetch the rest."""
    f = POW / f"{name}.parquet"
    old = pd.read_parquet(f) if f.exists() else None
    t0 = pd.Timestamp(start, tz="UTC")
    if old is not None and len(old):
        t0 = max(t0, old[keys[0]].max().floor("D") - overlap * D)
        old = old[old[keys[0]] < t0]
    new = fetch(t0)
    out = pd.concat([x for x in (old, new) if x is not None and len(x)])
    out = out.drop_duplicates(keys, keep="last").sort_values(keys).reset_index(drop=True)
    out.to_parquet(f)
    print(f"  {name:<9}{len(out):>9,} rows to {out[keys[0]].max():%Y-%m-%d %H:%M}", flush=True)


def _now():
    return pd.Timestamp.now(tz="UTC").floor("D")


def _elexon(dataset, value, step, param, extra=None):
    def fetch(t0):
        def one(a):
            b = a + pd.Timedelta(days=step)
            p = {"settlementDateFrom": f"{a:%F}", "settlementDateTo": f"{b - D:%F}"} if param == "settlement" else \
                {param[0]: f"{a:%F}T00:00Z", param[1]: f"{b:%F}T00:00Z"}
            return get(f"{ELEXON}/datasets/{dataset}", {**p, **(extra or {})}).json()["data"]
        df = pd.DataFrame(sum(_pmap(one, pd.date_range(t0, _now(), freq=f"{step}D")), []))
        out = pd.DataFrame({"t": _utc(df.startTime), "v": df[value].astype(float)})
        if "publish" in str(param[0]) and dataset != "INDO":
            out.insert(0, "issued", _utc(df.publishTime))
        if dataset == "MID":
            out = out[df.volume.values > 0]
        return out
    return fetch


PUB, FT = ("publishDateTimeFrom", "publishDateTimeTo"), ("from", "to")


def _system(t0):
    rows = sum(_pmap(lambda d: get(f"{ELEXON}/balancing/settlement/system-prices/{d:%F}").json()["data"], pd.date_range(t0, _now(), freq="D")), [])
    df = pd.DataFrame(rows)
    return pd.DataFrame({"t": _utc(df.startTime), "sip": df.systemSellPrice.astype(float), "niv": df.netImbalanceVolume.astype(float)})


def _package(name):
    return get(f"{NESO}/api/3/action/package_show", {"id": name}).json()["result"]["resources"]


def _curtailed(t0):
    """Accepted reductions of wind farms, MW. The file states average MW per half-hour: its 2024 total then matches the published 8.3 TWh."""
    parts = []
    for r in _package("wind-bmu-boa-volumes"):
        fy = r["name"].split()[-1]
        if fy[:2] == "20" and pd.Timestamp(f"{int(fy[:4]) + 1}-04-01", tz="UTC") > t0:
            parts.append(pd.read_csv(io.BytesIO(get(r["url"]).content), encoding="latin1"))
    b = pd.concat(parts)
    t = pd.to_datetime(b.Date, format="mixed").dt.tz_localize(UK).dt.tz_convert("UTC") + pd.to_timedelta((b.Settlement_Period - 1) * 30, unit="m")
    v = (-pd.to_numeric(b.BOA_Volume, errors="coerce").clip(upper=0)).groupby(t.astype("datetime64[ns, UTC]")).sum()
    v = v[v.index >= t0]
    return pd.DataFrame({"t": v.index, "v": v.values})


def _stack(t0):
    """The same from the live settlement stack, about 15 minutes after each half-hour. It equals the NESO file, which arrives a day later."""
    t0 = max(t0, pd.Timestamp.now(tz="UTC").floor("D") - 2 * D)
    u = pd.DataFrame(get(f"{ELEXON}/reference/bmunits/all").json())
    ids = set(u[u.fuelType == "WIND"].elexonBmUnit)

    def one(t):
        loc = t.tz_convert(UK)
        sp = int((t - loc.normalize().tz_convert("UTC")) / pd.Timedelta(minutes=30)) + 1
        try:
            rows = get(f"{ELEXON}/balancing/settlement/stack/all/bid/{loc:%F}/{sp}", retries=2).json()["data"]
        except RuntimeError:
            rows = []
        return (t, -2 * sum(r["volume"] for r in rows if r["id"] in ids)) if rows else None                  # MWh per half-hour to MW
    got = [x for x in _pmap(one, pd.date_range(t0, pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=30), freq="30min")) if x]
    return pd.DataFrame(got, columns=["t", "v"]).assign(t=lambda d: _utc(d.t))


def _capacity(t0):
    r = {x["name"]: x["id"] for x in _package("day-ahead-wind-forecast")}
    df = pd.concat([pd.read_csv(io.StringIO(get(f"{NESO}/datastore/dump/{r[k]}").text)) for k in ("Historic Day Ahead Wind Forecasts", "Day Ahead Wind Forecast")])
    c = pd.DataFrame({"t": _utc(df.Datetime_GMT), "v": pd.to_numeric(df.Capacity, errors="coerce")})
    c = c[(c.v > 9000) & (c.t >= t0)]
    c = c.groupby(c.t.dt.floor("D")).v.median().reset_index()
    return c


def _solar_out(t0):
    def one(a):
        r = get("https://api.pvlive.uk/pvlive/api/v4/gsp/0", {"start": f"{a:%F}T00:00:00", "end": f"{a + pd.Timedelta(days=90):%F}T00:00:00",
                                                                "extra_fields": "installedcapacity_mwp"}).json()
        return pd.DataFrame(r["data"], columns=r["meta"])
    df = pd.concat(_pmap(one, pd.date_range(t0, _now(), freq="90D"), 3))
    return pd.DataFrame({"t": _utc(df.datetime_gmt) - pd.Timedelta(minutes=30), "v": df.generation_mw.astype(float), "cap": df.installedcapacity_mwp.astype(float)})


def _tidy_solar(d):
    end = _utc(d.DATE_GMT.astype(str).str[:10] + " " + d.TIME_GMT.astype(str).str[:5])
    return pd.DataFrame({"issued": _utc(d.Forecast_Datetime.astype(str).str[:19]), "t": end - pd.Timedelta(minutes=30),        # stamped at the end
                         "v": pd.to_numeric(d.EMBEDDED_SOLAR_FORECAST), "cap": pd.to_numeric(d.EMBEDDED_SOLAR_CAPACITY)})


def _solar_fc(t0):
    """NESO embedded solar forecasts issued 05:00 to 12:00 UTC, first 40 hours. One database query per issue day."""
    res = {r["name"]: r["id"] for r in _package("embedded-wind-and-solar-forecasts")}
    cols = ",".join(f'"{c}"' for c in ("DATE_GMT", "TIME_GMT", "EMBEDDED_SOLAR_FORECAST", "EMBEDDED_SOLAR_CAPACITY", "Forecast_Datetime"))

    def one(a):
        rid = res.get(f"Embedded Solar and Wind Forecast Archive {a.year}")
        if rid is None:
            return None
        q = (f'SELECT {cols} FROM "{rid}" WHERE "Forecast_Datetime">=\'{a:%F} 05:00\' AND "Forecast_Datetime"<\'{a:%F} 12:00\' '
             f'AND "DATE_GMT"<"Forecast_Datetime"+INTERVAL \'40 hours\'')
        try:
            rows = get(f"{NESO}/api/3/action/datastore_search_sql", {"sql": q}, 3).json()["result"]["records"]
        except RuntimeError:
            return None
        return _tidy_solar(pd.DataFrame(rows)) if rows else None

    parts = [x for x in _pmap(one, pd.date_range(t0, _now(), freq="D"), 3) if x is not None]
    if "Embedded Solar and Wind Forecast" in res:                          # in force now, no issue time given: stamped with the time read
        now = _tidy_solar(pd.read_csv(io.StringIO(get(f"{NESO}/datastore/dump/{res['Embedded Solar and Wind Forecast']}").text)).assign(
            Forecast_Datetime=f"{pd.Timestamp.now(tz='UTC'):%Y-%m-%dT%H:%M:%S}"))
        parts.append(now[(now.t - now.issued) < pd.Timedelta(hours=48)])
    return pd.concat(parts)


def _day_ahead(t0):
    r = pd.read_csv(io.StringIO(get(f"{NESO}/datastore/dump/4f27eea5-7038-4f73-9740-e3e4ad47c26a").text))
    df = pd.DataFrame({"t": _utc(r.Date + " " + r["Delivery Period"].str[:5]), "v": r.Price.astype(float)})
    return df[df.t >= t0]


TABLES = {"wind": (["t"], _elexon("FUELHH", "generation", 7, "settlement", {"fuelType": "WIND"})),
          "demand": (["t"], _elexon("INDO", "demand", 7, PUB)),
          "windfor": (["issued", "t"], _elexon("WINDFOR", "generation", 1, PUB)),
          "ndf": (["issued", "t"], _elexon("NDF", "demand", 1, PUB, {"boundary": "N"})),
          "mid": (["t"], _elexon("MID", "price", 7, FT, {"dataProviders": "APXMIDP"})),
          "system": (["t"], _system), "curtailed": (["t"], _curtailed), "stack": (["t"], _stack), "capacity": (["t"], _capacity),
          "solar": (["t"], _solar_out), "solarfc": (["issued", "t"], _solar_fc), "da": (["t"], _day_ahead)}


def load(name):
    return pd.read_parquet(POW / f"{name}.parquet")


def as_of(f, uk_hour, cols=("v",), max_age=36):
    """For each target time, the latest value published by `uk_hour` UK time on the day before delivery."""
    day = f.t.dt.tz_convert(UK).dt.tz_localize(None).dt.normalize()
    cut = (day - D + pd.Timedelta(hours=uk_hour)).dt.tz_localize(UK).dt.tz_convert("UTC")
    g = f[(f.issued <= cut) & (f.issued > cut - pd.Timedelta(hours=max_age))]
    return g.sort_values("issued").drop_duplicates("t", keep="last").set_index("t")[list(cols)]


def as_of_lead(f, index, hours):
    """For each hour in `index`, the latest value published at least `hours` before it starts."""
    q = pd.DataFrame({"t": index}); q["issued"] = q.t - hours * H
    x = pd.merge_asof(q.sort_values("issued"), f.sort_values("issued"), on="issued", by="t")
    return x.set_index("t").v.reindex(index)


def assemble():
    """One row per hour: outturn, forecasts as known at 09:00 and 12:00 UK on D-1, and prices."""
    hh = load("wind").set_index("t").rename(columns={"v": "metered"})
    hh["curtailed"] = load("curtailed").set_index("t").v.reindex(hh.index)
    last = load("curtailed").t.max()
    hh.loc[hh.index <= last, "curtailed"] = hh.curtailed.fillna(0)
    if (POW / "stack.parquet").exists():
        hh["curtailed"] = hh.curtailed.fillna(load("stack").set_index("t").v)
    hh["wind"] = hh.metered + hh.curtailed                                  # what the farms could have delivered
    hh["demand"] = load("demand").set_index("t").v
    s = load("solar").set_index("t")
    hh["solar"], hh["solar_cap"] = s.v, s.cap.replace(0, np.nan)
    p = load("system").set_index("t")
    hh["sip"], hh["niv"], hh["mid"] = p.sip, p.niv, load("mid").set_index("t").v
    hh.to_parquet(DATA / "half_hourly.parquet")
    idx = pd.date_range(hh.index.min().floor("D"), _now() + 3 * D, freq="h").as_unit("ns")
    h = hh.resample("h").mean().reindex(idx)
    h["solar_cap"] = h.solar_cap.ffill(limit=24 * 40)
    cap = load("capacity").set_index("t").v.rolling(15, min_periods=1).median()
    h["wind_cap"] = cap.reindex(pd.date_range(idx[0], idx[-1], freq="D")).interpolate().ffill().bfill().reindex(idx.floor("D")).values
    h["da"] = load("da").set_index("t").v.reindex(idx)
    for k in (9, 12):
        h[f"wind_op_{k}"] = as_of(load("windfor"), k).v.reindex(idx)
        h[f"demand_op_{k}"] = as_of(load("ndf"), k).v.resample("h").mean().reindex(idx)
        x = as_of(load("solarfc"), k, ("v", "cap"), 8).resample("h").mean().reindex(idx)
        h[f"solar_op_{k}"], h[f"solar_op_cap_{k}"] = x.v, x.cap
    h.index.name = "t"
    h.to_parquet(DATA / "hourly.parquet")
    return h


def update(start=START):
    POW.mkdir(parents=True, exist_ok=True)
    for name, (keys, fetch) in TABLES.items():
        _update(name, keys, fetch, start)
    return assemble()


if __name__ == "__main__":
    print(update(*sys.argv[1:]).tail(30).T.to_string())
