"""search years only: how closely the monthly-payout cluster rule reproduces the frozen daily one"""
import time, csv, ne_old as N, pandas as pd
from functools import partial
S, desk = N.S, N.desk
if __name__ == "__main__":
    D = S.Data(N.NEW, "2024-12-31"); a, b = "2021-01-01", "2024-12-31"; mo = pd.period_range(a, b, freq="M"); out = []
    def go(name, f):
        S._one_per_cluster = f; o = S._orders(D, a, b)
        r = {}
        for n, x in o.items():
            z = S.settle(D, x); q = z.groupby("month")[["gross", "cost", "mwh"]].sum().reindex(mo, fill_value=0.); q.index = q.index.to_timestamp()
            r[n] = (set(map(tuple, x[["auction", "month", "cls", "src", "snk", "rule"]].astype(str).values)), desk.score(q, lags=1, best=1, freq="MS"))
        return r
    base = go("frozen", N._frozen_cluster); print("frozen", {k: (len(v[0]), round(v[1]["net"]), round(v[1]["t"], 2)) for k, v in base.items()}, flush=True)
    for m in (12, 24, 36):
        for k in (.7, .85, .95):
            r = go("x", partial(N.cluster_monthly, months=m, corr=k))
            for n in r:
                j = len(r[n][0] & base[n][0]) / len(r[n][0] | base[n][0]); q = r[n][1]
                out.append(dict(strategy=n, version=f"cluster on {m} monthly payouts, corr {k}", period="2021-2024", orders=len(r[n][0]), overlap=round(j, 3), net=round(q["net"]), net_per_mwh=round(q["net_per_mwh"], 4), t=round(q["t"], 2)))
                print(out[-1], flush=True)
    pd.DataFrame(out).to_csv("results/ne_cluster_test.csv", index=False)
