"""Download everything the imbalance strategy needs from the free Elexon Insights API (no key).

  dataset         what it is                                           used for
  system-prices   single imbalance price (SIP) and NIV per half hour   target and settlement
  MID (APXMIDP)   market index price per half hour                     the price we trade at
  FUELHH (WIND)   metered half-hourly wind generation                  recent wind forecast error
  INDO            initial national demand outturn                      recent demand forecast error
  WINDFOR         every hourly wind forecast, with its publish time    forward wind, revisions
  NDF             every national demand forecast, with publish time    forward demand
  IMBALNGC        NESO's indicated imbalance, with publish time        the operator's own view

Every forecast keeps its publish time, so features only use what was public at decision time.
Run:  python data.py   (resumes from data/parts if interrupted)
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from config import DATA, END, START

BASE = "https://data.elexon.co.uk/bmrs/api/v1"
_s = requests.Session()


def get(path, params=None, retries=6):
    for a in range(retries):
        try:
            r = _s.get(f"{BASE}/{path}", params=params, timeout=90)
            if r.status_code == 200:
                j = r.json()
                return j["data"] if isinstance(j, dict) else j
        except (requests.RequestException, ValueError):
            pass
        time.sleep(2 * (a + 1))
    raise RuntimeError(f"failed: {path} {params}")


def iso(t):
    return pd.Timestamp(t).strftime("%Y-%m-%dT%H:%MZ")


def _months(start=START, end=END):
    return list(pd.date_range(start, end, freq="MS", inclusive="left"))


def _cached(name, fetch_month):
    """Download month by month into data/parts so a big pull can resume."""
    out = []
    for m in _months():
        f = DATA / "parts" / f"{name}_{m:%Y%m}.parquet"
        if not f.exists() or m >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=40):
            df = fetch_month(m, m + pd.offsets.MonthBegin(1))
            df.to_parquet(f)
        out.append(pd.read_parquet(f))
        print(name, f"{m:%Y-%m}", len(out[-1]), flush=True)
    df = pd.concat(out, ignore_index=True)
    keys = ["publish", "target"] if "publish" in df.columns else ["start"]
    df = df.drop_duplicates(keys, keep="last").sort_values(keys)   # month windows overlap by one period
    df.to_parquet(DATA / f"{name}.parquet")
    return df


def _pmap(fn, items, workers=8):
    with ThreadPoolExecutor(workers) as ex:
        return sum(ex.map(fn, items), [])


def _days(a, b):
    return list(pd.date_range(a, b, freq="D", inclusive="left"))


# ---------------------------------------------------------------- outturn (one value per period)

def system_prices(a, b):
    rows = _pmap(lambda d: get(f"balancing/settlement/system-prices/{d.date()}"), _days(a, b))
    df = pd.DataFrame(rows)
    return pd.DataFrame({"start": pd.to_datetime(df.startTime, utc=True), "sip": df.systemSellPrice.astype(float),
                         "niv": df.netImbalanceVolume.astype(float)}).drop_duplicates("start", keep="last")


def mid(a, b):
    wins = [(d, min(d + pd.Timedelta(days=7), b)) for d in pd.date_range(a, b, freq="7D", inclusive="left")]
    rows = _pmap(lambda w: get("datasets/MID", {"from": iso(w[0]), "to": iso(w[1]), "dataProviders": "APXMIDP"}), wins)
    df = pd.DataFrame(rows)
    df = df[(df.dataProvider == "APXMIDP") & (df.volume > 0)]
    return pd.DataFrame({"start": pd.to_datetime(df.startTime, utc=True), "mid": df.price.astype(float),
                         "mid_vol": df.volume.astype(float)}).drop_duplicates("start", keep="last")


def wind_outturn(a, b):
    wins = [(d, min(d + pd.Timedelta(days=6), b - pd.Timedelta(days=1))) for d in pd.date_range(a, b, freq="7D", inclusive="left")]
    rows = _pmap(lambda w: get("datasets/FUELHH", {"settlementDateFrom": str(w[0].date()),
                                                    "settlementDateTo": str(w[1].date()), "fuelType": "WIND"}), wins)
    df = pd.DataFrame(rows)
    return pd.DataFrame({"start": pd.to_datetime(df.startTime, utc=True),
                         "wind": df.generation.astype(float)}).drop_duplicates("start", keep="last")


def demand_outturn(a, b):
    rows = _pmap(lambda d: get("datasets/INDO", {"publishDateTimeFrom": iso(d), "publishDateTimeTo": iso(d + pd.Timedelta(days=1))}),
                 _days(a, b))
    df = pd.DataFrame(rows)
    return pd.DataFrame({"start": pd.to_datetime(df.startTime, utc=True),
                         "demand": df.demand.astype(float)}).drop_duplicates("start", keep="last")


# ---------------------------------------------------------------- forecasts (keep every vintage)

def _vintages(dataset, value, a, b, max_lead_h, extra=None):
    def one(d):
        p = {"publishDateTimeFrom": iso(d), "publishDateTimeTo": iso(d + pd.Timedelta(days=1))}
        p.update(extra or {})
        return get(f"datasets/{dataset}", p)
    df = pd.DataFrame(_pmap(one, _days(a, b)))
    df = pd.DataFrame({"publish": pd.to_datetime(df.publishTime, utc=True), "target": pd.to_datetime(df.startTime, utc=True),
                       "value": df[value].astype(float)})
    lead = df.target - df.publish
    df = df[(lead >= pd.Timedelta(0)) & (lead <= pd.Timedelta(hours=max_lead_h))]
    return df.drop_duplicates(["publish", "target"])


def windfor(a, b):
    return _vintages("WINDFOR", "generation", a, b, 48)


def ndf(a, b):
    return _vintages("NDF", "demand", a, b, 8, {"boundary": "N"})


def imbalngc(a, b):
    return _vintages("IMBALNGC", "imbalance", a, b, 8, {"boundary": "N"})


COLUMNS = {"system_prices": ["start", "sip", "niv"], "mid": ["start", "mid", "mid_vol"], "wind_outturn": ["start", "wind"],
           "demand_outturn": ["start", "demand"], "windfor": ["publish", "target", "value"], "ndf": ["publish", "target", "value"],
           "imbalngc": ["publish", "target", "value"]}


def _safe(name, fn):
    """An empty API answer (e.g. a day not yet published) becomes an empty frame, not a crash."""
    def run(a, b):
        try:
            return fn(a, b)
        except (KeyError, AttributeError):
            return pd.DataFrame(columns=COLUMNS[name])
    return run


SOURCES = {n: _safe(n, f) for n, f in {"system_prices": system_prices, "mid": mid, "wind_outturn": wind_outturn,
           "demand_outturn": demand_outturn, "windfor": windfor, "ndf": ndf, "imbalngc": imbalngc}.items()}


def refresh(days=4):
    """Live mode: re-download the last few days of every source and merge into the history files.
    If a history file is missing (fresh machine), download the full history first."""
    now = pd.Timestamp.now(tz="UTC")
    a, b = (now - pd.Timedelta(days=days)).floor("D"), END
    for name, fn in SOURCES.items():
        path = DATA / f"{name}.parquet"
        if not path.exists():
            _cached(name, fn)
        old = pd.read_parquet(path)
        new = fn(a, b)
        keys = ["publish", "target"] if "publish" in new.columns else ["start"]
        df = pd.concat([old, new], ignore_index=True).drop_duplicates(keys, keep="last").sort_values(keys)
        df.to_parquet(path)
        print("refreshed", name, len(new), flush=True)


def load(name):
    return pd.read_parquet(DATA / f"{name}.parquet")


if __name__ == "__main__":
    import sys
    for name in (sys.argv[1:] or SOURCES):
        _cached(name, SOURCES[name])
