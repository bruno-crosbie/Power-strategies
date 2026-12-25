"""Real GB batteries on the same public data: income per unit, and balancing acceptance rates per region.

  schedule income     physical notification (MWh) x day-ahead price of the hour
  balancing income    accepted offer and bid cashflows (Elexon EBOCF)
  ancillary income    auction quantity x clearing price (NESO)
Not included, because no public unit-level data exists: intraday trading gains, imbalance settlement, capacity market, contracts.

Outputs  results/fleet_monthly.csv   unit, month, £ by stream, cycles
         results/fleet_units.csv     unit, power, estimated duration, zone
         data/accept.parquet         region, half-hour: accepted share of spare headroom and mean price, both directions
"""
from pathlib import Path

import numpy as np
import pandas as pd

from fetch import DATA, FLEET_START, load
from sites import REGION, RES


def main():
    files = sorted((DATA / "fleet").glob("*.parquet"))
    df = pd.concat([pd.read_parquet(f) for f in files])
    sites = pd.read_csv(RES / "sites.csv").set_index("bmu")
    df = df[df.bmUnit.isin(sites.index)]
    x = df.pivot_table(index=["bmUnit", "t"], columns="kind", values="v", aggfunc="sum").fillna(0.0)
    for c in ("pn", "offer_mwh", "bid_mwh", "offer_gbp", "bid_gbp"):
        if c not in x:
            x[c] = 0.0
    x = x.reset_index()
    da = load("da").set_index("t").da
    x["da"] = x.t.dt.floor("h").map(da)
    mid = load("mid").set_index("t").mid
    x["mid"] = x.t.map(mid)
    x["net"] = x.pn + x.offer_mwh + x.bid_mwh

    # power: the larger of the schedule and auction quantity ever seen; duration: daily swing of cumulative energy
    p = (x.groupby("bmUnit").net.quantile(.9995) * 2).clip(lower=0)
    pc = (-x.groupby("bmUnit").net.quantile(.0005) * 2).clip(lower=0)
    mw = pd.concat([p, pc, sites.qmax.reindex(p.index)], axis=1).max(axis=1)
    reg = sites.mw_reg.reindex(p.index)
    mw = mw.where(~((reg > 0) & (mw > 1.15 * reg)), reg)
    x["day"] = x.t.dt.tz_convert("Europe/London").dt.floor("D")
    e = np.where(x.net < 0, -x.net * .87, -x.net)
    x["cum"] = pd.Series(e, x.index).groupby(x.bmUnit).cumsum()
    g = x.groupby(["bmUnit", "day"]).cum
    swing = (g.max() - g.min()).groupby("bmUnit").quantile(.97)
    units = pd.DataFrame({"mw": mw.round(1), "duration": (swing / mw).round(2)})
    units = units.join(sites[["name", "party", "lat", "lon", "zone", "tlf"]])
    units["region"] = units.zone.map(REGION)
    x["month"] = x.t.dt.tz_convert("Europe/London").dt.strftime("%Y-%m")
    x["sched"], x["sched_mid"] = x.pn * x.da, x.pn * x.mid
    x["bm"] = x.offer_gbp + x.bid_gbp
    x["dis"] = x.net.clip(lower=0)
    m = x.groupby(["bmUnit", "month"]).agg(sched=("sched", "sum"), sched_mid=("sched_mid", "sum"), offer=("offer_gbp", "sum"),
                                         bid=("bid_gbp", "sum"), offer_mwh=("offer_mwh", "sum"), bid_mwh=("bid_mwh", "sum"),
                                         dis=("dis", "sum"), days=("day", "nunique")).reset_index()
    a = load("eac_units")
    ng = sites.reset_index().set_index("ng").bmu
    a["bmUnit"] = a.unit.map(ng)
    a["month"] = a.month.dt.strftime("%Y-%m")
    a["kind"] = np.where(a["product"].str[0] == "D", "response", "reserve")
    a = a.dropna(subset=["bmUnit"]).pivot_table(index=["bmUnit", "month"], columns="kind", values="gbp", aggfunc="sum").reset_index()
    m = m.merge(a, on=["bmUnit", "month"], how="outer").fillna(0.0)
    m = m[m.month >= FLEET_START[:7]]
    m.round(1).to_csv(RES / "fleet_monthly.csv", index=False)
    units.to_csv(RES / "fleet_units.csv")

    # acceptance: accepted energy over the headroom left by the schedules of units active that day
    x = x.merge(units[["mw", "region"]], left_on="bmUnit", right_index=True)
    x = x[(x.mw >= 5) & x.region.notna()]
    full = x[["bmUnit", "day", "mw", "region"]].drop_duplicates()              # active unit-days
    act = full.groupby(["region", "day"]).mw.sum().rename("mw")
    r = x.groupby(["region", "t", "day"]).agg(pn=("pn", "sum"), om=("offer_mwh", "sum"), og=("offer_gbp", "sum"), bm=("bid_mwh", "sum"),
                                              bg=("bid_gbp", "sum")).reset_index().merge(act.reset_index(), on=["region", "day"])
    up, dn = r.mw * .5 - r.pn, r.mw * .5 + r.pn
    out = pd.DataFrame({"region": r.region, "t": r.t, "mw": r.mw, "of": (r.om / up).clip(0, 1), "op": r.og / r.om.where(r.om > .5),
                        "bf": (-r.bm / dn).clip(0, 1), "bp": r.bg / r.bm.where(r.bm < -.5)})
    out.loc[out.op.isna(), "of"] = 0
    out.loc[out.bp.isna(), "bf"] = 0
    out.to_parquet(DATA / "accept.parquet", index=False)
    return units, m, out


if __name__ == "__main__":
    u, m, o = main()
    print(u.describe(), u.groupby("region").mw.agg(["sum", "count"]))
    print(o.groupby("region")[["mw", "of", "op", "bf", "bp"]].mean().round(3))
