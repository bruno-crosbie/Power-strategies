"""Behaviour of each unit and station. Writes results/*.csv and the page data in docs/plants/data."""
import json

import numpy as np
import pandas as pd

from fetch import DATA, HERE
from model import cost, fleet, market, panel

RES = HERE / "results"
BANDS = [-1e9, 2500, 5000, 7500, 10000, 15000, 1e9]
BLAB = ["under 2.5", "2.5-5", "5-7.5", "7.5-10", "10-15", "over 15"]


def table(kinds, fl, mk):
    f = fl[fl.kind.isin(kinds)].set_index("u")
    p = panel(f.index)
    p = p.merge(mk[["d", "sp", "t", "sip", "niv", "mid", "m12", "fuel", "peak", "tight", "winter", "hour"]], on=["d", "sp"], how="inner")
    p["cap"] = p.u.map(cap(p))
    p["station"], p["owner"], p["eff"] = p.u.map(f.station), p.u.map(f.owner), p.u.map(f.eff).astype("float32")
    for c in ("offer_mwh", "bid_mwh", "offer_gbp", "bid_gbp"):
        p[c] = p[c].fillna(0)
    # Elexon's volume record is missing for some accepted trades that do have a cash flow: volume = cash / first-step price there
    for a, b, px in (("offer_mwh", "offer_gbp", "offer1"), ("bid_mwh", "bid_gbp", "bid1")):
        gap = (p[a] == 0) & (p[b] != 0) & (p[px].abs() > 1)
        v = (p[b] / p[px]).where(gap)
        v = v.where((v > 0) if a == "offer_mwh" else (v < 0))
        p[a] = p[a].where(v.isna(), v)
    p["year"] = p.d.str[:4].astype("int16")
    return p.sort_values(["u", "t"]).reset_index(drop=True)


def cap(p):
    """Capacity = 99.5th percentile of the declared limit while the unit was available."""
    return p[p.mel > 0].groupby("u").mel.quantile(.995)


def events(p):
    """Starts, trips and run lengths from metered output, on complete consecutive half-hours."""
    g = p.groupby("u", sort=False)
    step = g.t.diff().eq(pd.Timedelta("30min"))
    f = p.out / p.cap
    on = f > .10
    prev, prev2 = on.groupby(p.u).shift(1), on.groupby(p.u).shift(2)
    start = step & on & prev.eq(False) & prev2.eq(False)
    f2, pnf = f.groupby(p.u).shift(2), p.pn / p.cap
    f1 = f.groupby(p.u).shift(1)
    was = f2.where(f2 > f1, f1)
    bid = p.bid_mwh * 2 / p.cap
    bidp = bid.groupby(p.u).shift(1).fillna(0)
    prevpn = pnf.groupby(p.u).shift(1)
    trip = step & (was > .30) & (f < .05) & (f1 >= .05) & (pnf > .30) & (prevpn > .30) & (bid > -.05) & (bidp > -.05)
    return on, start, trip


def med(x):
    return float(np.nanmedian(x)) if len(x) and np.isfinite(x).any() else None


def rnd(o, n=2):
    if isinstance(o, dict):
        return {str(k): rnd(v, n) for k, v in o.items()}
    if isinstance(o, (list, tuple, np.ndarray)):
        return [rnd(v, n) for v in o]
    if isinstance(o, (float, np.floating)):
        return round(float(o), n) if np.isfinite(o) else None
    return o.item() if isinstance(o, np.generic) else o


def common(p):
    """Columns every fuel type shares."""
    p["on"], p["start"], p["trip"] = events(p)
    p["avail"] = p.mel / p.cap
    p["room"] = (p.mel - p.pn).clip(lower=0)
    p["idle"] = (p.pn <= .02 * p.cap) & (p.avail > .5)
    p["band"] = pd.cut(p.m12, BANDS, labels=False)
    p["cost"] = cost(p.fuel, p.eff)
    # accepted trades are only counted where both the volume and the cash exist
    return p


def waiting(p):
    """Per unit and tight day: was it available with no schedule in the evening peak, and what was it then paid?"""
    k = p[p.peak & p.tight & (p.winter > 0)]
    g = k.groupby(["winter", "d", "u"])
    z = g.agg(station=("station", "first"), owner=("owner", "first"), cap=("cap", "first"), av=("avail", "median"), pn=("pn", "max"), hh=("pn", "size"), offer=("offer_avg", "median"),
              cost=("cost", "median"), top=("offer_max", "max"), sip=("sip", "max")).reset_index()
    day = p[p.tight].groupby(["d", "u"]).agg(gbp=("offer_gbp", "sum"), mwh=("offer_mwh", "sum")).reset_index()
    z = z.merge(day, on=["d", "u"], how="left")
    z["waiting"] = (z.av > .5) & (z.pn <= .02 * z.cap)
    return z


def per_unit(p):
    out = []
    for u, x in p.groupby("u"):
        seen = x[x.mel.notna() & x.out.notna()]
        act = seen[seen.mel.rolling(48 * 60, min_periods=1).max() > 0]
        yrs = max(len(act) / 17532, 1 / 12)
        runh = act.on.sum() / 2
        run, idl = x[x.on & (x.room > .05 * x.cap)], x[x.idle]
        out.append(dict(
            u=u, station=x.station.iat[0], owner=x.owner.iat[0], mw=float(x.cap.iat[0]), first=act.d.min(), last=act.d.max(), years=yrs,
            twh_yr=float(act.out.clip(lower=0).sum() / 2e6 / yrs), load_factor=float(act.out.clip(lower=0).mean() / x.cap.iat[0]), run_share=float(act.on.mean()),
            starts_yr=float(act.start.sum() / yrs), run_h=float(runh / max(act.start.sum(), 1)), availability=float(act.avail.clip(0, 1).mean()),
            avail_winter=float(act[act.winter > 0].avail.clip(0, 1).mean()),
            trips=int(act.trip.sum()), run_hours=float(runh), trips_per_1000h=float(1000 * act.trip.sum() / max(runh, 1)),
            min_mw=float(x[x.on & (x.out > 0)].out.quantile(.05)),
            offer_income=float(x.offer_gbp.sum()), offer_mwh=float(x.offer_mwh.sum()), bid_income=float(x.bid_gbp.sum()), bid_mwh=float(x.bid_mwh.sum()),
            offer_run=med((run.offer_avg / run.cost).values), offer_idle=med((idl.offer_avg / idl.cost).values),
            bid_ratio=med((x[x.on].bid1 / x[x.on].cost).values), over_1000=float((x[x.room > .05 * x.cap].offer_avg >= 1000).mean())))
    return pd.DataFrame(out)


