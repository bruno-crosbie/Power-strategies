"""Which units are switched off: cheapest first inside the chain, against sharing by output. Uses the MW actually switched off north of each boundary,
so only the choice of unit is tested.

  python who.py 2025-01-01 2025-12-31 dev
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

import model as M
import zones
from build import kinds
from fetch import DATA
from zones import HERE


def cube(a, b):
    """Half-hour x unit arrays of declared output, bid price paid by the operator and MW switched off, for Scottish units."""
    z, k = zones.unit_zone(), kinds()
    us = [u for u in z if z[u] <= 3 and k.get(u) in ("wind", "hyd", "gas", "ps", "bat")]
    P = []
    for m in pd.period_range(a, b, freq="M"):
        f = f"{m}.parquet"
        pn, bd = pd.read_parquet(DATA / "pn" / f), pd.read_parquet(DATA / "bod" / f)
        ac = pd.read_parquet(DATA / "actions" / f, columns=["u", "d", "sp", "bid_mwh"])
        x = DATA / "panel" / f
        if x.exists():
            q = pd.read_parquet(x, columns=["u", "d", "sp", "pn", "bid1"])
            q = q[q.u.isin(us) & ~q.u.isin(set(pn.u))]
            pn, bd = pd.concat([pn, q.rename(columns={"pn": "mw"})[["u", "d", "sp", "mw"]]]), pd.concat([bd, q.rename(columns={"bid1": "bid"})[["u", "d", "sp", "bid"]]])
        pv = lambda d, c: d[d.u.isin(us) & d.d.between(a, b)].drop_duplicates(["d", "sp", "u"], keep="last").pivot(index=["d", "sp"], columns="u", values=c).reindex(columns=us)
        n = pv(pn, "mw")
        P.append((n, pv(bd, "bid").reindex(n.index), pv(ac, "bid_mwh").reindex(n.index)))
    n, b, o = (pd.concat([p[i] for p in P]) for i in range(3))
    keep = n.sum(1) > 0
    return n[keep], -b[keep], (-2 * o[keep]).fillna(0), np.array([z[u] for u in us]), [k[u] for u in us]


def main(a, b, tag):
    n, price, off, zone, kind = cube(a, b)
    avail = n.clip(lower=0).fillna(0).to_numpy()
    off = np.minimum(off.to_numpy(), np.maximum(avail, off.to_numpy()))
    act = np.minimum(off, avail)                                      # storage can be pushed into charging; that part is left out here
    need = np.stack([act[:, zone <= i].sum(1) for i in range(4)], 1)
    pr = price.to_numpy()
    pr = np.where(np.isfinite(pr), pr, 9999.0)
    r = np.random.default_rng(0).uniform(0, 1e-3, pr.shape)           # ties are broken at random
    x, short = M.dispatch_many(need, avail, pr + r, zone)
    band = np.diff(np.c_[np.zeros(len(need)), need], axis=1)          # MW by zone
    share = np.zeros_like(avail)
    for i in range(4):
        q = zone == i
        s = avail[:, q].sum(1, keepdims=True)
        share[:, q] = np.divide(avail[:, q] * band[:, [i]], s, out=np.zeros_like(avail[:, q]), where=s > 0)
    u = pd.DataFrame({"zone": zone, "kind": kind, "declared": avail.sum(0) / 2, "actual": act.sum(0) / 2, "merit": x.sum(0) / 2, "share": share.sum(0) / 2,
                      "paid": np.where(act > 0, act * np.where(pr < 9999, pr, 0), 0).sum(0) / 2}, index=n.columns)
    out = {}
    for c, v in (("merit", x), ("share", share)):
        out[c] = {"unit_half_hour_mae": float(np.abs(v - act).mean()), "wrong_share": float(np.abs(v - act).sum() / 2 / act.sum()),
                  "rank": float(u[u.actual > 0][[c, "actual"]].corr("spearman").iloc[0, 1]), "r2_unit_total": float(1 - ((u[c] - u.actual) ** 2).sum() / ((u.actual - u.actual.mean()) ** 2).sum())}
    out["payment_actual"], out["payment_merit"] = float((act * np.where(pr < 9999, pr, 0)).sum() / 2), float((x * np.where(pr < 9999, pr, 0)).sum() / 2)
    out["mwh"] = float(act.sum() / 2)
    print(json.dumps(out, indent=1))
    print(u.sort_values("actual", ascending=False).head(14).round(0))
    u.to_parquet(DATA / f"who_{tag}.parquet")
    json.dump(out, open(HERE / "results" / f"who_{tag}.json", "w"), indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
