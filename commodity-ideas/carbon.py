"""Idea 5: California carbon around quarterly auctions. Usage: carbon.py train | test

The index for day D reflects trading up to D-1, so a purchase after results is priced at
the index two business days later. Three early results dates (February and May 2013, November
2021) were overwritten on the state's page and are set by the usual gap to the auction.
"""
import glob
import json
import os
import sys
import zipfile
import numpy as np
import pandas as pd

GHG = os.environ.get("GHG_DIR", "/tmp/w/ghg")
SIDE, FIN = 0.0015, 0.03


def prices():
    fr = []
    for f in glob.glob(f"{GHG}/*.zip"):
        z = zipfile.ZipFile(f)
        n = z.namelist()[0]
        if n.endswith(".csv"):
            fr.append(pd.read_csv(z.open(n), parse_dates=["OPR_DT"])[["OPR_DT", "GHG_PRC_IDX"]])
    s = pd.concat(fr).drop_duplicates("OPR_DT").set_index("OPR_DT").GHG_PRC_IDX.sort_index()
    return s.reindex(pd.bdate_range(s.index[0], s.index[-1])).ffill(limit=5)


def trades(p, legs, h, mult=1.0):
    out = []
    v, idx = p.values, p.index
    for a, r in pd.read_csv("auctions.csv", parse_dates=[0, 1]).values:
        net = 0.0
        if legs in ("pre", "both"):
            i = idx.searchsorted(a)
            if i - h < 0 or i >= len(v):
                continue
            net += -(v[i] / v[i - h] - 1) - 2 * SIDE * mult
        if legs in ("post", "both"):
            i = idx.searchsorted(r) + 2
            if i + h >= len(v):
                continue
            net += v[i + h] / v[i] - 1 - 2 * SIDE * mult - FIN * (idx[i + h] - idx[i]).days / 365
        out.append((a, net))
    s = pd.Series(dict(out))
    return s[s.notna()]


def stats(s):
    return dict(t=round(s.mean() / s.std() * len(s) ** .5, 2), auctions=len(s), net_total_pct=round(100 * s.sum(), 1),
                net_per_year_pct=round(400 * s.mean(), 2), win_rate=round((s > 0).mean(), 2),
                without_best2_pct=round(100 * (s.sum() - s.nlargest(2).sum()), 1), first=str(s.index[0])[:10], last=str(s.index[-1])[:10])


if __name__ == "__main__":
    p = prices()
    if sys.argv[1] == "train":
        p = p[:"2018-12-31"]
        rows = [dict(legs=l, days=h, **stats(trades(p, l, h))) for l in ("pre", "post", "both") for h in (5, 10, 20)]
        t = pd.DataFrame(rows)
        t.to_csv("results/training_carbon.csv", index=False)
        b = t.loc[t.t.idxmax()]
        json.dump(dict(version=[b.legs, int(b.days)], versions_tried=len(t), training=json.loads(b.to_json())), open("results/frozen_carbon.json", "w"), indent=1)
        print(p.dropna().index[0], len(p), "\n", t.to_string())
    else:
        l, h = json.load(open("results/frozen_carbon.json"))["version"]
        s = trades(p, l, h)["2019":]
        d = trades(p, l, h, 2.0)["2019":]
        r = dict(**stats(s), net_double_cost_pct=round(100 * d.sum(), 1))
        r["passed"] = bool(r["t"] >= 2 and r["net_double_cost_pct"] > 0 and r["without_best2_pct"] > 0)
        s.to_csv("results/unseen_carbon_trades.csv", header=["net"])
        json.dump(r, open("results/unseen_carbon.json", "w"), indent=1)
        print(json.dumps(r, indent=1))
