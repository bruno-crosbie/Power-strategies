"""The 2-hour-ahead wind and demand forecast, remade in seconds between the full runs.

A full run (live.py 2) saves its blends and fitted parameters. This step fetches the newest operator forecasts, outturn and declared
output, and applies those parameters. It fits nothing and needs no weather files. The imbalance model calls it at every decision,
because the value of the forecast to that trade is gone when its inputs are 4 hours old (RULES2.md).

  python quick.py       write data/state/gaps.csv, which the imbalance model reads
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

import market
import nowcast
import units
from farms import FARMS, REGION

STATE = market.DATA / "state"
KEEP, MAX_AGE = 10, 26                                                          # days of history saved, hours a saved state may be used
COLS = ["wind", "demand", "solar", "wind_cap"]
H, D = pd.Timedelta(hours=1), pd.Timedelta(days=1)


def save(h, noon, today, two):
    STATE.mkdir(parents=True, exist_ok=True)
    now = pd.Timestamp.now(tz="UTC")
    d = h.loc[h.index >= now.floor("D") - KEEP * D, COLS].copy()
    for tag, s in (("noon", noon), ("today", today)):
        for n, x in s.items():
            d[f"{tag}_{n}"] = x.reindex(d.index).values
    d.to_parquet(STATE / "recent.parquet")
    (STATE / "fitted.json").write_text(json.dumps({"made": f"{now:%Y-%m-%dT%H:%M:%SZ}", **{n: {"ridge": list(map(float, two[n]["weights"])), "trees": two[n]["trees"]} for n in ("wind", "demand")}}))


def _fresh(t0):
    """Hourly outturn since t0, and the operator forecasts published since."""
    day = t0.floor("D")
    get = lambda name, a: market.TABLES[name][1](a)
    w, c, d, s = (get(n, a).drop_duplicates("t", keep="last").set_index("t") for n, a in (("wind", day), ("stack", t0), ("demand", day), ("solar", day)))
    hh = pd.DataFrame({"wind": w.v + c.v.reindex(w.index), "demand": d.v, "solar": s.v})
    return hh.resample("h").mean(), {n: get(k, day - D) for n, k in (("wind", "windfor"), ("demand", "ndf"))}


def forecast():
    """Engine and operator, MW, for the hours whose 2-hour-ahead forecast can be made now. None when the saved state is too old."""
    if not (STATE / "fitted.json").exists():
        return None
    fitted, h = json.loads((STATE / "fitted.json").read_text()), pd.read_parquet(STATE / "recent.parquet")
    now = pd.Timestamp.now(tz="UTC")
    age = (now - pd.Timestamp(fitted["made"])) / H
    if age > MAX_AGE:
        return None
    new, vint = _fresh(now.floor("h") - 14 * H if age < 10 else pd.Timestamp(fitted["made"]).floor("h") - 6 * H)
    for c in new:
        x = new[c].reindex(h.index)
        h[c] = x.where(x.notna(), h[c])
    pn = units._declared(now.floor("D") - D, now.floor("D")).reindex(columns=list(FARMS))
    pn = pn[~pn.index.duplicated()].groupby(lambda t: t.floor("h")).mean()
    S = lambda tag: {n: h[f"{tag}_{n}"] for n in ("wind", "demand", "solar")}
    o = nowcast.run(h[COLS], S("noon"), S("today"), leads=(2,), declared=pn, regions=np.array(REGION), vint=vint, fitted=fitted)[2]
    out = pd.DataFrame({f"{n}_{k}": o[n][k] for n in ("wind", "demand") for k in ("p", "op")}, index=h.index)
    out = out[(out.index > now - 3 * H) & (out.index <= now + 2 * H)]
    out.attrs["made"] = fitted["made"]
    return out


if __name__ == "__main__":
    f = STATE / "gaps.csv"
    f.unlink(missing_ok=True)
    d = forecast()
    if d is None:
        print("::warning::no saved weather state, or it is too old")
    else:
        d.round(1).rename_axis("t").to_csv(f)
        print("fitted", d.attrs["made"], d.round().to_string(), sep="\n")
