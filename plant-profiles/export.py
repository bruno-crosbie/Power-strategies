"""Run every fuel type, then write results/*.csv and the page data in docs/plants/data."""
import json
import re
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from fetch import DATA, HERE
from model import fleet, market
from profiles import BLAB, common, med, per_unit, rnd, table, waiting

RES, OUT = HERE / "results", HERE.parent / "docs/plants/data"
KINDS = {"CCGT": "Gas (combined cycle)", "BATTERY": "Battery", "OCGT": "Gas turbine", "ENGINE": "Gas engine", "PS": "Pumped storage", "COAL": "Coal", "BIOMASS": "Biomass", "NUCLEAR": "Nuclear"}
CHP = {"Fawley", "Fellside", "Grangemouth", "Immingham"}            # heat-led plant: power offers do not reflect running cost


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def so_share(us):
    """Accepted offers flagged by the system operator as taken for a network reason, by unit and day."""
    fs = sorted((DATA / "boa").glob("*.parquet"))
    b = pd.concat([pd.read_parquet(f, columns=["u", "n", "so", "d", "sp"], filters=[("u", "in", list(us))]) for f in fs])
    return b.groupby(["u", "d", "sp"], as_index=False).so.max()


def detail(st, x, cases):
    """Everything the page shows for one station."""
    cap = x.groupby("u").cap.first().sum()
    x = x.assign(m=x.d.str[:7])
    g = x.groupby("m")
    n_hh = x.groupby(["m", "u"]).size().groupby("m").max()
    gen = x.out.clip(lower=0).groupby(x.m).sum() / n_hh / cap
    room = x[(x.room > .05 * x.cap) & x.offer_avg.notna()]
    months = sorted(x.m.unique())
    off = room.groupby("m").offer_avg.median()
    bid = x[x.pn > .05 * x.cap].groupby("m").bid1.median()
    out = {"months": months, "lf": gen.reindex(months), "avail": g.mel.sum().div(n_hh).div(cap).reindex(months), "offer": off.reindex(months), "bid": bid.reindex(months),
           "cost": g.cost.median().reindex(months), "mid": g.mid.median().reindex(months), "off_gbp": g.offer_gbp.sum().reindex(months) / 1e6, "bid_gbp": g.bid_gbp.sum().reindex(months) / 1e6,
           "starts": g.start.sum().reindex(months), "trips": g.trip.sum().reindex(months)}
    out = {k: list(v) for k, v in out.items()}
    mo = x.d.str[5:7].astype(int)
    sh = x.out / x.cap
    h = sh.groupby([mo, x.hour]).mean().unstack().reindex(index=range(1, 13), columns=range(24))
    out["heat"] = [list(r) for r in h.values * 100]
    k = room[room.peak]
    val = k.offer_avg / k.cost if x.eff.notna().any() else k.offer_avg
    q = val.groupby(k.band).quantile([.25, .5, .75, .95]).unstack().reindex(range(6))
    out["bands"] = {"n": list(val.groupby(k.band).size().reindex(range(6)).fillna(0).astype(int)), **{f"p{int(c * 100)}": list(q[c]) for c in q}}
    y = x.groupby("year")
    out["years"] = [[int(a), float(b.out.clip(lower=0).sum() / 2e6), int(b.start.sum()), int(b.trip.sum()), float(b.offer_gbp.sum() / 1e6), float(b.offer_mwh.sum() / 1e3), float(b.bid_gbp.sum() / 1e6),
                     float(b.bid_mwh.sum() / 1e3)] for a, b in y]
    dd = x.groupby("d").agg(g=("offer_gbp", "sum"), m=("offer_mwh", "sum"), mar=("m12", "min"), top=("offer_max", "max"), sip=("sip", "max")).nlargest(8, "g")
    out["days"] = [[d, r.g / 1e6, r.m, r.g / max(r.m, 1), r.mar / 1e3, r.sip] for d, r in dd[dd.g > 0].iterrows()]
    c = cases[cases.u.isin(x.u.unique())].sort_values("publishTime").tail(12)[::-1]
    out["outages"] = [[r.u.split("_")[-1], r.publishTime.strftime("%Y-%m-%d %H:%M"), r.stated_h, r.actual_h, r.cause_group] for r in c.itertuples()]
    return rnd(out, 3)


def run(kinds):
    fl, mk = fleet(), market()
    f = fl[fl.kind.isin(kinds)]
    p = common(table(kinds, fl, mk))
    p = p.merge(so_share(f.u), on=["u", "d", "sp"], how="left")
    p["so"] = p.so.fillna(False).astype(bool)
    un = per_unit(p)
    un["kind"] = un.u.map(f.set_index("u").kind)
    p["so_gbp"], p["long_gbp"] = p.offer_gbp.where(p.so, 0), p.offer_gbp.where(p.niv < 0, 0)
    un = un.merge(p.groupby("u").agg(so_gbp=("so_gbp", "sum"), long_gbp=("long_gbp", "sum"), tight_gbp=("offer_gbp", lambda s: s[p.loc[s.index, "tight"]].sum()),
                                    margin_gbp=("offer_gbp", lambda s: (s - p.loc[s.index, "offer_mwh"] * p.loc[s.index, "cost"]).sum())).reset_index(), on="u")
    if kinds == ["BATTERY"]:
        un = un.merge(battery(p), on="u", how="left")
    z = waiting(p)
    cs = pd.read_parquet(DATA / "sample.parquet")
    det = {st: detail(st, x, cs) for st, x in p.groupby("station")}
    ty = None
    extra = {}
    if kinds == ["CCGT"]:
        extra = gas_findings(p[~p.station.isin(CHP)], z[~z.station.isin(CHP)])
    trips = p[p.trip][["u", "station", "owner", "t", "cap", "d", "sp", "sip", "mid"]].copy()
    return un, z, det, trips, extra


def battery(p):
    out = []
    for u, x in p.groupby("u"):
        x = x[x.mel.notna()]
        act = x[x.d >= x[x.out.abs() > .3 * x.cap].d.min()] if (x.out.abs() > .3 * x.cap).any() else x
        days = max(act.d.nunique(), 1)
        dis, ch = act.out.clip(lower=0), (-act.out).clip(lower=0)
        # skipped: system short, offer at least £5 under the price, over 20% of power spare, nothing accepted
        k = act[(act.niv > 0) & (act.offer_avg < act.sip - 5) & (act.room > .2 * act.cap)]
        k2 = act[(act.offer_avg.notna()) & (act.bid1.notna()) & (act.bid1 > -500) & (act.offer1 < 1000)]
        out.append(dict(u=u, cycles=float(dis.sum() / 2 / x.cap.iat[0] / days), dis_price=float((dis * act.mid).sum() / max(dis.sum(), 1e-9)), ch_price=float((ch * act.mid).sum() / max(ch.sum(), 1e-9)),
                        skipped=float((k.offer_mwh <= 0).mean()) if len(k) > 200 else np.nan, skip_n=len(k), spread=med((k2.offer1 - k2.bid1).values), offer_over_mid=med((k2.offer1 - k2.mid).values),
                        bm_mwh_share=float((act.offer_mwh.sum() - act.bid_mwh.sum()) / max((dis.sum() + ch.sum()) / 2, 1e-9)), charges=bool((act.out < -.2 * act.cap).any())))
    return pd.DataFrame(out)


def gas_findings(p, z):
    r = p[(p.room > .1 * p.cap) & p.offer_avg.notna()]
    r = r.assign(mu=r.offer_avg / r.cost)
    e = {"bands": BLAB, "by_band": {}}
    for nm, q in (("idle", r[r.idle]), ("running", r[~r.idle])):
        e["by_band"][nm] = {a: list(q.groupby("band").mu.quantile(b).reindex(range(6))) for a, b in (("p25", .25), ("p50", .5), ("p75", .75), ("p90", .9))}
    # same unit in different conditions: each unit's median by margin band over its own median with over 15 GW spare
    e["within"] = {}
    for nm, q in (("idle", r[r.idle]), ("running", r[~r.idle])):
        t = q.groupby(["u", "band"]).mu.agg(["median", "size"]).query("size >= 20")["median"].unstack()
        t = t.div(t[5], axis=0)
        e["within"][nm] = {"p50": list(t.median().reindex(range(6))), "p25": list(t.quantile(.25).reindex(range(6))), "p75": list(t.quantile(.75).reindex(range(6))), "n": list(t.count().reindex(range(6)))}
    e["band_hours"] = list(p.drop_duplicates(["d", "sp"]).groupby("band").size().reindex(range(6)) / 2)
    # accepted trades: price paid over cost, volume weighted
    acc = p[p.offer_mwh > 0]
    e["paid_year"] = [[int(y), g.offer_gbp.sum() / 1e6, g.offer_mwh.sum() / 1e6, g.offer_gbp.sum() / g.offer_mwh.sum(), (g.cost * g.offer_mwh).sum() / g.offer_mwh.sum(), g.so_gbp.sum() / g.offer_gbp.sum(),
                       g.tight_gbp_ if False else float(g.offer_gbp[g.tight].sum() / g.offer_gbp.sum()), g.long_gbp.sum() / g.offer_gbp.sum()] for y, g in acc.groupby("year")]
    e["bid_year"] = [[int(y), g.bid_gbp.sum() / 1e6, g.bid_mwh.sum() / 1e6] for y, g in p.groupby("year")]
    w = z.groupby("winter")
    e["tight"] = [[int(a), int(g.d.nunique()), int(g.waiting.sum()), int((g.waiting & (g.gbp > 0)).sum()), float(g[g.waiting].gbp.sum() / 1e6), float(g[g.waiting].d.nunique() / g.d.nunique())] for a, g in w]
    # test 1
    rec = z[z.offer.notna()].assign(mu=lambda t: t.offer / t.cost)
    t = rec.groupby(["winter", "station"]).mu.agg(["median", "size"]).query("size >= 5")["median"].unstack(0)
    hab = []
    for a in t.columns:
        if a + 1 in t:
            q = t[[a, a + 1]].dropna()
            if len(q) >= 8:
                hab.append([int(a), len(q), float(q[a].corr(q[a + 1], method="spearman"))])
    e["habit"] = hab
    # sensitivity to efficiency
    e["sens"] = {}
    for de in (-.03, 0, .03):
        c = p.fuel / (p.eff + de) + 2.5
        q = r.offer_avg / c.loc[r.index]
        m = q.groupby([r.idle, r.band]).median()
        e["sens"][str(de)] = {"idle_tight": m[(True, 1)], "idle_loose": m[(True, 5)], "running_tight": m[(False, 1)], "running_loose": m[(False, 5)]}
    # does the offer follow the local need rather than the national margin? same station, high-price days by margin
    big = p.groupby(["d", "station"]).agg(g=("offer_gbp", "sum"), m=("offer_mwh", "sum"), mar=("m12", "min"), so=("so_gbp", "sum")).reset_index()
    big = big[big.m > 100]
    big["px"] = big.g / big.m
    hi = big[big.px > 1000]
    e["high_days"] = {"n": len(hi), "tight": int((hi.mar < 5000).sum()), "gbp": hi.g.sum() / 1e6, "gbp_tight": hi[hi.mar < 5000].g.sum() / 1e6, "so": float(hi.so.sum() / hi.g.sum()),
                      "top": [[a.d, a.station, a.g / 1e6, a.px, a.mar / 1e3, a.so / a.g] for a in hi.nlargest(25, "g").itertuples()]}
    tot = p.groupby("station").offer_gbp.sum().sort_values(ascending=False)
    e["conc"] = {"top5": float(tot.head(5).sum() / tot.sum()), "stations": len(tot), "total": tot.sum() / 1e9}
    # stack: what each station asks by margin
    pk = r[r.peak & (r.year >= 2023)]
    s = pk.groupby(["station", "band"]).mu.agg(["median", "size"]).reset_index()
    s = s[s["size"] >= 10]
    mw = p.groupby(["station", "u"]).cap.first().groupby("station").sum()
    e["stack"] = {st: {"mw": mw[st], "eff": float(p[p.station == st].eff.iat[0]), "mu": [float(v) if v == v else None for v in g.set_index("band")["median"].reindex(range(6))]} for st, g in s.groupby("station")}
    return e


if __name__ == "__main__":
    RES.mkdir(exist_ok=True)
    (OUT / "s").mkdir(parents=True, exist_ok=True)
    from returns import sample
    sample().to_parquet(DATA / "sample.parquet")
    jobs = [["CCGT"], ["BATTERY"], ["OCGT", "ENGINE"], ["PS", "COAL", "BIOMASS", "NUCLEAR"]]
    with ProcessPoolExecutor(2) as ex:
        R = list(ex.map(run, jobs))
    un = pd.concat([r[0] for r in R])
    un.round(4).to_csv(RES / "units.csv", index=False)
    pd.concat([r[1] for r in R]).round(1).to_csv(RES / "tight_days.csv.gz", index=False)
    pd.concat([r[3] for r in R]).to_csv(RES / "trips.csv", index=False)
    for r in R:
        for st, d in r[2].items():
            (OUT / "s" / f"{slug(st)}.json").write_text(json.dumps(d, separators=(",", ":")))
    (RES / "gas.json").write_text(json.dumps(rnd(R[0][4], 4), indent=1))
    print(json.dumps(rnd({k: v for k, v in R[0][4].items() if k != "stack"}, 3)))
