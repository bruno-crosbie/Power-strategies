"""Pull half-hourly behaviour of every large controllable GB unit from the public Elexon Insights API (no key).

  python fetch.py units            fleet list (stations, batteries, small engines)
  python fetch.py bod pn mel out boa cash dyn market remit      one or more datasets, resumable, one parquet per month

Files go to $PLANT_DATA (default ./data). Nothing is interpolated: a missing half-hour stays missing.
"""
import datetime as dt
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import orjson
import pandas as pd
import requests

B = "https://data.elexon.co.uk/bmrs/api/v1/"
HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("PLANT_DATA", HERE / "data"))
START, END = dt.date(2019, 1, 1), dt.date(2026, 12, 24)          # metered output by unit starts in 2019
WORKERS = int(os.environ.get("WORKERS", 10))
S = requests.Session()
S.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=32))


def get(path, params=None):
    err = None
    for k in range(6):
        try:
            r = S.get(B + path, params=params, timeout=180)
            if r.status_code == 200:
                j = orjson.loads(r.content)
                return j["data"] if isinstance(j, dict) and "data" in j else j
            err = f"{r.status_code} {r.text[:200]}"
            if r.status_code in (400, 404):
                break
        except (requests.RequestException, orjson.JSONDecodeError) as e:
            err = repr(e)
        time.sleep(2 ** k)
    raise RuntimeError(f"{path}: {err}")


def months():
    d, out = START, []
    while d <= END:
        n = (d.replace(day=28) + dt.timedelta(days=5)).replace(day=1)
        out.append((d, min(n - dt.timedelta(days=1), END)))
        d = n
    return out[::-1] if os.environ.get("NEWEST_FIRST") else out     # two processes can work from both ends


def units():
    return pd.read_csv(HERE / "units.csv")


def chunks(x, n):
    x = list(x)
    return [x[i:i + n] for i in range(0, len(x), n)]


def save(rows, name, a, dedupe=None):
    d = pd.DataFrame(rows)
    if len(d) and dedupe:
        d = d.drop_duplicates(dedupe, keep="last")
    for c in d.select_dtypes("float64"):
        d[c] = d[c].astype("float32")
    p = DATA / name / f"{a:%Y-%m}.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    d.to_parquet(p, index=False)
    return f"{name} {a:%Y-%m} {len(d):,}"


def stream(ds, a, b, us, extra=None):
    q = [("from", f"{a}T00:00Z"), ("to", f"{b}T23:30Z")] + [("bmUnit", u) for u in us]
    return get(f"datasets/{ds}/stream", q)


# each job returns compact tuples so that a month fits in memory
def j_bod(a, b, us):
    return [(r["bmUnit"], r["settlementDate"], r["settlementPeriod"], r["pairId"], r["levelFrom"], r["offer"], r["bid"])
            for r in stream("BOD", a, b, us)]


def j_lvl(ds):
    def f(a, b, us):
        return [(r["bmUnit"], r["settlementDate"], r["settlementPeriod"], r["timeFrom"], r["timeTo"], r["levelFrom"], r["levelTo"])
                for r in stream(ds, a, b, us)]
    return f


def j_out(a, b, us):
    q = [("settlementDateFrom", str(a)), ("settlementDateTo", str(b))] + [("bmUnit", u) for u in us]
    return [(r["bmUnit"], r["settlementDate"], r["settlementPeriod"], r["quantity"]) for r in get("datasets/B1610/stream", q)]


def j_boa(a, b, us):
    return [(r["bmUnit"], r["acceptanceNumber"], r["acceptanceTime"], r["timeFrom"], r["timeTo"], r["levelFrom"], r["levelTo"],
             r["soFlag"], r["settlementDate"], r["settlementPeriodFrom"]) for r in stream("BOALF", a, b, us)]


def j_dyn(a, b, us):
    out = []
    for ds, c in (("SEL", "level"), ("NDZ", "notice"), ("MNZT", "periodMin"), ("MZT", "periodMin")):
        out += [(ds, r["bmUnit"], r["time"], r[c]) for r in stream(ds, a, b, us)]
    return out


SPEC = {   # name: (job, units per call, columns)
    "bod": (j_bod, 12, ["u", "d", "sp", "pair", "level", "offer", "bid"]),
    "pn": (j_lvl("PN"), 25, ["u", "d", "sp", "t0", "t1", "l0", "l1"]),
    "mel": (j_lvl("MELS"), 25, ["u", "d", "sp", "t0", "t1", "l0", "l1"]),
    "out": (j_out, 25, ["u", "d", "sp", "mwh"]),
    "boa": (j_boa, 40, ["u", "n", "at", "t0", "t1", "l0", "l1", "so", "d", "sp"]),
    "dyn": (j_dyn, 60, ["ds", "u", "t", "v"]),
}


def average_level(d):
    """Mean MW over each half-hour from the from/to level segments."""
    t0, t1 = pd.to_datetime(d.t0), pd.to_datetime(d.t1)
    w = (t1 - t0).dt.total_seconds().clip(lower=0)
    d = d.assign(w=w, x=(d.l0 + d.l1) / 2 * w)
    g = d.groupby(["u", "d", "sp"], sort=False)[["x", "w"]].sum()
    g = g[g.w > 0]
    return (g.x / g.w).astype("float32").rename("mw").reset_index()


def pull(name, only=None):
    job, n, cols = SPEC[name]
    us = units().u
    with ThreadPoolExecutor(WORKERS) as ex:
        for a, b in months():
            if (DATA / name / f"{a:%Y-%m}.parquet").exists():
                continue
            t = time.time()
            rows = [r for f in [ex.submit(job, a, b, c) for c in chunks(us, n)] for r in f.result()]
            d = pd.DataFrame(rows, columns=cols).drop_duplicates()
            del rows
            if name in ("pn", "mel"):
                d = average_level(d)
            if name == "bod":
                d = d.drop_duplicates(["u", "d", "sp", "pair"])
            print(save(d, name, a), f"{time.time() - t:.0f}s", flush=True)


def j_cash(d, us):
    out = {}
    for kind in ("volumes", "cashflows"):
        for side in ("offer", "bid"):
            q = [("bmUnit", u) for u in us] if kind == "volumes" else None        # the filter slows the cash flow endpoint and speeds up the volume one
            for r in get(f"balancing/settlement/indicative/{kind}/all/{side}/{d}", q):
                if r["bmUnit"] not in us:
                    continue
                if kind == "volumes":
                    if r["dataType"] != "Original" or not r["totalVolumeAccepted"]:
                        continue
                    v = r["totalVolumeAccepted"]
                else:
                    v = r.get("totalCashflow")
                    if v is None:
                        v = sum(x or 0 for x in r["bidOfferPairCashflows"].values())
                    if not v:
                        continue
                out.setdefault((r["bmUnit"], r["settlementDate"], r["settlementPeriod"]), {})[f"{side}_{'mwh' if kind == 'volumes' else 'gbp'}"] = v
    return [dict(u=k[0], d=k[1], sp=k[2], **v) for k, v in out.items()]


def cash():
    us = set(units().u)
    with ThreadPoolExecutor(WORKERS) as ex:
        for a, b in months():
            if (DATA / "cash" / f"{a:%Y-%m}.parquet").exists():
                continue
            days = [a + dt.timedelta(i) for i in range((b - a).days + 1)]
            print(save([r for x in ex.map(lambda d: j_cash(d, us), days) for r in x], "cash", a), flush=True)


def market():
    def day(d):
        p = [(str(d), r["settlementPeriod"], r["startTime"], r["systemSellPrice"], r["netImbalanceVolume"]) for r in get(f"balancing/settlement/system-prices/{d}")]
        n = d + dt.timedelta(1)
        # margin forecast: the last value published at least 1 h and 4 h before the half-hour, and the last before noon the day before
        best = {}
        for r in get("datasets/LOLPDRM/stream", {"publishDateTimeFrom": f"{d - dt.timedelta(1)}T00:00Z", "publishDateTimeTo": f"{n}T00:00Z"}):
            if r["settlementDate"] != str(d) or r["deratedMargin"] is None:
                continue
            pub, st = r["publishTime"], r["startTime"]
            lead = (dt.datetime.fromisoformat(st[:-1]) - dt.datetime.fromisoformat(pub[:-1])).total_seconds() / 3600
            for k, ok in (("m1", lead >= 1), ("m4", lead >= 4), ("m12", lead >= 11.9)):
                key = (r["settlementPeriod"], k)
                if ok and (key not in best or best[key][0] < pub):
                    best[key] = (pub, r["deratedMargin"], r["lossOfLoadProbability"])
        return [dict(d=x[0], sp=x[1], t=x[2], sip=x[3], niv=x[4], **{k: best.get((x[1], k), (0, None))[1] for k in ("m1", "m4", "m12")},
                     lolp1=best.get((x[1], "m1"), (0, 0, None))[2]) for x in p]

    with ThreadPoolExecutor(WORKERS) as ex:
        for a, b in months():
            if (DATA / "market" / f"{a:%Y-%m}.parquet").exists():
                continue
            days = [a + dt.timedelta(i) for i in range((b - a).days + 1)]
            m = pd.DataFrame([r for x in ex.map(day, days) for r in x])
            mid = []
            for i in range(0, len(days), 6):
                mid += get("balancing/pricing/market-index", {"from": f"{days[i]}T00:00Z", "to": f"{days[min(i + 6, len(days) - 1)]}T23:30Z", "dataProviders": "APXMIDP"})
            mid = pd.DataFrame(mid).drop_duplicates("startTime").set_index("startTime")
            m["mid"], m["midvol"] = m.t.map(mid.price), m.t.map(mid.volume)
            fu = pd.DataFrame(get("datasets/FUELHH/stream", {"settlementDateFrom": str(a), "settlementDateTo": str(b)}))
            fu = fu.drop_duplicates(["startTime", "fuelType"], keep="last").pivot(index="startTime", columns="fuelType", values="generation")
            m = m.merge(fu.add_prefix("f_"), left_on="t", right_index=True, how="left")
            print(save(m, "market", a), flush=True)


REMIT_START = dt.date(2017, 6, 1)
KEEP = ["mrid", "revisionNumber", "publishTime", "createdTime", "messageType", "eventType", "unavailabilityType", "participantId", "assetId",
        "affectedUnit", "fuelType", "normalCapacity", "availableCapacity", "unavailableCapacity", "eventStatus", "eventStartTime",
        "eventEndTime", "cause", "relatedInformation", "outageProfile"]


def remit():
    def day(d):
        rows = get("datasets/REMIT/stream", {"publishDateTimeFrom": f"{d}T00:00Z", "publishDateTimeTo": f"{d + dt.timedelta(1)}T00:00Z"})
        for r in rows:
            r["outageProfile"] = orjson.dumps(r.get("outageProfile") or []).decode()
        return [{k: r.get(k) for k in KEEP} for r in rows]

    global START
    keep, START = START, REMIT_START
    with ThreadPoolExecutor(WORKERS) as ex:
        for a, b in months():
            if (DATA / "remit" / f"{a:%Y-%m}.parquet").exists():
                continue
            days = [a + dt.timedelta(i) for i in range((b - a).days + 1)]
            print(save([r for x in ex.map(day, days) for r in x], "remit", a, ["mrid", "revisionNumber", "publishTime"]), flush=True)
    START = keep


def build_units():
    """Fleet: fuel type from Elexon; batteries from the battery page's auction-record list; small engines by owner."""
    seen = {}
    ref = {r["elexonBmUnit"]: r for r in get("reference/bmunits/all") if r["elexonBmUnit"]}
    q = [dt.date(y, m, 15) for y in range(START.year, END.year + 1) for m in (1, 4, 7, 10)]
    with ThreadPoolExecutor(WORKERS) as ex:
        for rows in ex.map(lambda d: get("balancing/physical/all", {"dataset": "MELS", "settlementDate": str(d), "settlementPeriod": 36}), q):
            for r in rows:
                if r["bmUnit"]:
                    seen[r["bmUnit"]] = max(seen.get(r["bmUnit"], 0), r["levelFrom"])
    bat = set(pd.read_csv(HERE.parent / "battery/results/sites.csv").query("mw_reg >= 20").bmu)
    extra = {**{f"T_FIDL-{i}": "COAL" for i in (1, 2, 3, 4)}, "T_RUGGT-6": "OCGT", "T_RUGGT-7": "OCGT", "T_HUMR-2": "ENGINE", "E_PETEM3": "BATTERY",
             "T_WBURB-41": "BATTERY", "E_CUXTB-1": "BATTERY", **{f"T_USKMB-{i}": "BATTERY" for i in (2, 3, 4, 5)}}
    engines = ("UK Power Reserve", "Conrad Energy", "Peak Gen")
    out = []
    for u, mel in seen.items():
        r = ref.get(u, {})
        f = r.get("fuelType")
        kind = extra.get(u) or ("BATTERY" if u in bat else f if f in ("CCGT", "OCGT", "COAL", "PS", "NUCLEAR", "BIOMASS") else
                                "ENGINE" if mel >= 20 and any(e in (r.get("leadPartyName") or "") for e in engines) else None)
        if kind and mel > 0:
            out.append(dict(u=u, ng=r.get("nationalGridBmUnit"), kind=kind, name=r.get("bmUnitName"), party=r.get("leadPartyName"), mel=mel,
                            gsp=r.get("gspGroupName"), tlf=r.get("transmissionLossFactor")))
    d = pd.DataFrame(out).sort_values(["kind", "u"])
    d.to_csv(HERE / "units.csv", index=False)
    print(d.kind.value_counts())


if __name__ == "__main__":
    for a in sys.argv[1:]:
        {"units": build_units, "cash": cash, "market": market, "remit": remit}.get(a, lambda: pull(a))()
