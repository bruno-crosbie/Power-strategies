"""Assemble docs/plants/data/stations.json, gas.json and days.json from results/."""
import json

import numpy as np
import pandas as pd

from export import CHP, KINDS, OUT, RES, slug
from fetch import DATA
from model import fleet, market
from profiles import common, rnd, table

DAYS = {"2025-01-08": "8 January 2025", "2021-11-24": "24 November 2021", "2022-12-12": "12 December 2022", "2026-12-08": "8 December 2026", "2021-09-15": "15 September 2021"}


def tidy(n):
    return n.title().replace("Bess", "BESS") if n.isupper() and " " in n else n


def wm(g, c, w="mw"):
    k = g[c].notna()
    return float((g[c] * g[w])[k].sum() / g[w][k].sum()) if k.any() else None


def stations():
    u = pd.read_csv(RES / "units.csv")
    t = pd.read_csv(RES / "tight_days.csv.gz")
    t = t[t.offer.notna()]
    out = []
    for (st, kind), g in u.groupby(["station", "kind"]):
        k = t[t.station == st]
        mu = (k.offer / k.cost).median() if k.cost.notna().any() else None
        r = dict(id=slug(st), name=tidy(st), kind=kind, owner=g.owner.iat[0], mw=float(g.mw.sum()), units=len(g), first=g["first"].min()[:7], last=g["last"].max()[:7], twh=float(g.twh_yr.sum()), lf=wm(g, "load_factor"),
                 starts=wm(g, "starts_yr"), run_h=wm(g, "run_h"), avail=wm(g, "avail_winter"), trips=int(g.trips.sum()), trip_rate=float(1000 * g.trips.sum() / max(g.run_hours.sum(), 1)) if g.run_hours.sum() > 2000 else None,
                 off_m=float(g.offer_income.sum() / 1e6), off_gwh=float(g.offer_mwh.sum() / 1e3), bid_m=float(g.bid_income.sum() / 1e6), bid_gwh=float(g.bid_mwh.sum() / 1e3), so=float(g.so_gbp.sum() / max(g.offer_income.sum(), 1)),
                 tight=float(g.tight_gbp.sum() / max(g.offer_income.sum(), 1)), long=float(g.long_gbp.sum() / max(g.offer_income.sum(), 1)), years=wm(g, "years"))
        if kind == "CCGT" and st not in CHP:
            r.update(mu_run=wm(g, "offer_run"), mu_idle=wm(g, "offer_idle"), mu_tight=mu, bid_ratio=wm(g, "bid_ratio"), margin_m=float(g.margin_gbp.sum() / 1e6))
        if kind == "BATTERY":
            r.update({c: wm(g, c) for c in ("cycles", "dis_price", "ch_price", "skipped", "spread", "offer_over_mid", "bm_mwh_share")}, charges=bool(g.charges.astype(bool).any()))
        r["text"] = sentence(r)
        out.append(r)
    out = [r for r in out if r["years"] > .15]
    return sorted(out, key=lambda r: -r["mw"])


def sentence(r):
    k, s = r["kind"], []
    if k == "BATTERY":
        s.append(f"Discharges {r['cycles']:.1f} MWh per MW a day")
        if r["dis_price"] and r["ch_price"]:
            s.append(f"sells {'£%.0f/MWh' % (r['dis_price'] - r['ch_price'])} above its charging price")
        if r.get("skipped") is not None and r["skipped"] == r["skipped"]:
            s.append(f"passed over in {100 * r['skipped']:.0f}% of the half-hours when it was cheaper than the final price")
        return ", ".join(s) + "."
    lf = r["lf"]
    s.append("Runs most of the time" if lf > .5 else "Runs about half the time" if lf > .33 else "Runs in part of the year or day" if lf > .1 else "Rarely runs and is held for short peaks")
    if r["starts"] > 100:
        s.append(f"starts {r['starts']:.0f} times a year per unit")
    if r.get("mu_run"):
        s.append(f"asks {r['mu_run']:.1f} times running cost when already on")
        if r.get("mu_tight"):
            s.append(f"{r['mu_tight']:.1f} times on tight evenings")
    if r["bid_gwh"] < -1.5 * max(r["off_gwh"], 50):
        s.append("is mostly paid to run less rather than more")
    elif r["off_gwh"] > 300 and r["off_gwh"] > .12 * r["twh"] * 1e3 * r["years"]:
        s.append(f"{100 * r['off_gwh'] / 1e3 / (r['twh'] * r['years']):.0f}% of its output was bought by the grid operator")
    return ", ".join(s) + "."


def days():
    fl, mk = fleet(), market()
    mk = mk[mk.d.isin(DAYS)]
    p = common(table(["CCGT"], fl, mk))
    p = p[~p.station.isin(CHP)]
    out = {}
    for d, lab in DAYS.items():
        m = mk[mk.d == d].sort_values("sp")
        x = p[p.d == d]
        x = x.assign(o=x.out.where(x.out.notna(), x.pn + 2 * x.offer_mwh + 2 * x.bid_mwh).clip(lower=0))
        g = x.groupby(["station", "sp"]).agg(o=("o", "sum"), pn=("pn", "sum"), mel=("mel", "sum"), gbp=("offer_gbp", "sum"), mwh=("offer_mwh", "sum")).reset_index()
        rows = []
        for st, q in g.groupby("station"):
            q = q.set_index("sp").reindex(range(1, 49)).fillna(0)
            if q.mel.max() < 20:
                continue
            asked = x[x.station == st].groupby("sp").offer_avg.median().reindex(range(1, 49))
            rows.append([st, list(q.o.round()), list(q.pn.round()), list(q.mel.round()), list(q.gbp.round()), list(asked.round())])
        rows.sort(key=lambda r: -sum(r[4]))
        out[d] = dict(label=lab, sip=list(m.sip), mid=list(m.mid), margin=list(m.m1.fillna(m.m4) / 1e3), niv=list(m.niv), rows=rows, total=float(g.gbp.sum() / 1e6), metered=bool(x.out.notna().any()))
    return out


if __name__ == "__main__":
    S = stations()
    (OUT / "stations.json").write_text(json.dumps(rnd(dict(kinds=KINDS, rows=S), 3), separators=(",", ":")))
    g = json.loads((RES / "gas.json").read_text())
    (OUT / "gas.json").write_text(json.dumps(g, separators=(",", ":")))
    (OUT / "days.json").write_text(json.dumps(rnd(days(), 1), separators=(",", ":")))
    d = pd.DataFrame(S)
    print(len(d), d.groupby("kind").agg(n=("name", "size"), mw=("mw", "sum"), off=("off_m", "sum"), bid=("bid_m", "sum")).round(0).to_string())
    print(d[d.kind == "BATTERY"][["name", "mw", "cycles", "dis_price", "ch_price", "skipped", "spread", "offer_over_mid", "charges", "off_m"]].head(45).round(2).to_string())
    for t in d.sort_values("off_m", ascending=False).head(12).itertuples():
        print(t.name, "|", t.text)
