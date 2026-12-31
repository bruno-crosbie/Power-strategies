"""Download everything the network model needs from the public NESO and Elexon services (no key). Resumable, one parquet per month.

  python fetch.py neso        constraint costs, boundary limits and flows, wind reductions, demand, trades
  python fetch.py actions     accepted bids and offers of every unit: MWh and pounds
  python fetch.py pn out bod  declared output, metered output and bid prices of wind and hydro units
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

B = "https://data.elexon.co.uk/bmrs/api/v1/"
N = "https://api.neso.energy/api/3/action/package_show?id="
DATA = Path(os.environ.get("NETWORK_DATA", Path(__file__).resolve().parent / "data"))
START = dt.date.fromisoformat(os.environ.get("NETWORK_START", "2023-01-01"))
END = dt.date.fromisoformat(os.environ.get("NETWORK_END", str(dt.date.today() - dt.timedelta(days=1))))
WORKERS = int(os.environ.get("WORKERS", 6))
S = requests.Session()
S.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=32))
PACKS = ["thermal-constraint-costs", "constraint-breakdown", "day-ahead-constraint-flows-and-limits", "24-months-ahead-constraint-limits", "24-months-ahead-constraint-cost-forecast",
         "wind-bmu-boa-volumes", "operational-transparency-forum-network-congestion-data", "constraint-management-intertrip-service-information-cmis", "historic-demand-data",
         "historic-gtma-grid-trade-master-agreement-trades-data"]


def get(url, params=None):
    err = None
    for k in range(6):
        try:
            r = S.get(url if url.startswith("http") else B + url, params=params, timeout=180)
            if r.status_code == 200:
                j = r.json()
                return j["data"] if isinstance(j, dict) and "data" in j else j
            err = f"{r.status_code} {r.text[:200]}"
            if r.status_code in (400, 404):
                break
        except (requests.RequestException, json.JSONDecodeError) as e:
            err = repr(e)
        time.sleep(2 ** k)
    raise RuntimeError(f"{url}: {err}")


def neso(packs=PACKS):
    for p in packs:
        out = DATA / "neso" / p
        out.mkdir(parents=True, exist_ok=True)
        for x in get(N + p)["result"]["resources"]:
            if x["format"].upper() not in ("CSV", "XLSX"):
                continue
            f = out / (re.sub(r"[^A-Za-z0-9]+", "_", x["name"]) + "." + x["format"].lower())
            year = re.search(r"Demand_Data_(\d{4})", f.name)
            if year and (int(year[1]) < START.year or (f.exists() and int(year[1]) < END.year)):          # old years are not used, and finished years do not change
                continue
            r = S.get(x["url"], timeout=300)
            r.raise_for_status()
            f.write_bytes(r.content)
            print(p, f.name, f.stat().st_size, flush=True)


def neso_csv(pack, match=""):
    d = pd.concat([pd.read_csv(f, encoding="utf-8-sig", low_memory=False) for f in sorted((DATA / "neso" / pack).glob(f"*{match}*.csv"))], ignore_index=True)
    return d


def months():
    d, out = START.replace(day=1), []
    while d <= END:
        n = (d + dt.timedelta(days=32)).replace(day=1)
        out.append((d, min(n - dt.timedelta(days=1), END)))
        d = n
    return out[::-1]


def wind_units():
    from zones import ALL
    hydro = [x["elexonBmUnit"] for x in get("reference/bmunits/all") if x["fuelType"] == "NPSHYD" and x["elexonBmUnit"]]
    return sorted({u for _, _, us in ALL.values() for u in us.split()} | set(hydro))


def _actions(d):
    """Accepted MWh by unit, period and side. 'Original' leaves out volume that was later tagged, so the larger of Original and Tagged is kept."""
    out = {}
    for side in ("bid", "offer"):
        for r in get(f"balancing/settlement/indicative/volumes/all/{side}/{d}"):
            v = r["totalVolumeAccepted"]
            if v and r["dataType"] in ("Original", "Tagged"):
                o = out.setdefault((r["bmUnit"], str(d), r["settlementPeriod"]), {})
                k = side + "_mwh"
                o[k] = v if abs(v) > abs(o.get(k, 0)) else o[k]
        for r in get(f"balancing/settlement/indicative/cashflows/all/{side}/{d}"):
            v = r.get("totalCashflow")
            if v:
                out.setdefault((r["bmUnit"], str(d), r["settlementPeriod"]), {})[side + "_gbp"] = v
    return [dict(u=k[0], d=k[1], sp=k[2], **v) for k, v in out.items()]


def _average(rows):
    d = pd.DataFrame(rows, columns=["u", "d", "sp", "t0", "t1", "l0", "l1"]).drop_duplicates()
    w = (pd.to_datetime(d.t1) - pd.to_datetime(d.t0)).dt.total_seconds()
    d = d.assign(w=w, x=(d.l0 + d.l1) / 2 * w)
    g = d.groupby(["u", "d", "sp"])[["x", "w"]].sum()
    return (g.x / g.w).rename("mw").reset_index()


def _pn(a, b, us):
    q = [("from", f"{a}T00:00Z"), ("to", f"{b}T23:30Z")] + [("bmUnit", u) for u in us]
    return [(r["bmUnit"], r["settlementDate"], r["settlementPeriod"], r["timeFrom"], r["timeTo"], r["levelFrom"], r["levelTo"]) for r in get("datasets/PN/stream", q)]


def _out(a, b, us):
    q = [("settlementDateFrom", str(a)), ("settlementDateTo", str(b))] + [("bmUnit", u) for u in us]
    return [(r["bmUnit"], r["settlementDate"], r["settlementPeriod"], r["quantity"] * 2) for r in get("datasets/B1610/stream", q)]


def _bod(a, b, us):
    q = [("from", f"{a}T00:00Z"), ("to", f"{b}T23:30Z")] + [("bmUnit", u) for u in us]
    return [(r["bmUnit"], r["settlementDate"], r["settlementPeriod"], r["bid"]) for r in get("datasets/BOD/stream", q) if r["pairId"] == -1]


def pull(name):
    (DATA / name).mkdir(parents=True, exist_ok=True)
    us = None if name == "actions" else wind_units()
    with ThreadPoolExecutor(WORKERS) as ex:
        for a, b in months():
            f = DATA / name / f"{a:%Y-%m}.parquet"
            if f.exists() and f.stat().st_mtime > time.mktime((b + dt.timedelta(days=2)).timetuple()):
                continue
            t = time.time()
            if name == "actions":
                d = pd.DataFrame([r for x in ex.map(_actions, [a + dt.timedelta(i) for i in range((b - a).days + 1)]) for r in x])
            else:
                n = 12 if name == "bod" else 25
                rows = [r for x in ex.map(lambda c: {"pn": _pn, "out": _out, "bod": _bod}[name](a, b, c), [us[i:i + n] for i in range(0, len(us), n)]) for r in x]
                d = _average(rows) if name == "pn" else pd.DataFrame(rows, columns=["u", "d", "sp", "mw" if name == "out" else "bid"]).drop_duplicates(["u", "d", "sp"], keep="last")
            for c in d.select_dtypes("float64"):
                d[c] = d[c].astype("float32")
            d.to_parquet(f, index=False)
            print(name, f"{a:%Y-%m}", len(d), f"{time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        neso() if name == "neso" else pull(name)
