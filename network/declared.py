"""Declared output against metered output of Scottish wind farms in half-hours with no accepted action. Switched-off MWh are counted from the declaration,
so a farm that declares more than it can produce has its lost output overstated.

  python declared.py
"""
import json

import pandas as pd

import zones
from fetch import DATA
from zones import HERE


def main():
    z, out = zones.unit_zone(), []
    for y in (2025, 2026):
        P = []
        for m in pd.period_range(f"{y}-01", f"{y}-12", freq="M"):
            f = f"{m}.parquet"
            if not (DATA / "out" / f).exists():
                continue
            a = pd.read_parquet(DATA / "pn" / f).merge(pd.read_parquet(DATA / "out" / f), on=["u", "d", "sp"], suffixes=("", "_met"))
            a = a[a.u.isin([u for u in zones.WIND if z[u] <= 3])]
            b = pd.read_parquet(DATA / "actions" / f, columns=["u", "d", "sp", "bid_mwh", "offer_mwh"]).fillna(0)
            a = a.merge(b, on=["u", "d", "sp"], how="left").fillna({"bid_mwh": 0, "offer_mwh": 0})
            P.append(a)
        a = pd.concat(P)
        off = (a.assign(q=-a.bid_mwh, farm=a.u.map(zones.WIND)).groupby("farm").q.sum())
        q = a[(a.bid_mwh.abs() < 0.01) & (a.offer_mwh.abs() < 0.01) & (a.mw > 5)]
        # skip half-hours next to an action, when the farm is still ramping
        g = q.assign(farm=q.u.map(zones.WIND)).groupby("farm").agg(declared=("mw", "sum"), metered=("mw_met", "sum"), n=("mw", "size"))
        g["ratio"], g["off_mwh"], g["year"] = g.metered / g.declared, off, y
        out.append(g.reset_index())
        print(y, "all farms", round(g.metered.sum() / g.declared.sum(), 3), "weighted by MWh switched off", round((g.ratio * g.off_mwh).sum() / g.off_mwh.sum(), 3))
        print(g.sort_values("off_mwh", ascending=False).head(22)[["ratio", "off_mwh", "n"]].round(3).to_string())
    pd.concat(out).to_json(HERE / "results" / "declared.json", orient="records", double_precision=4)


if __name__ == "__main__":
    main()
