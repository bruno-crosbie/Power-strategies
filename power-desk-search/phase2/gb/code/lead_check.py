"""Lead's check of the older-year score: (1) scramble everything after 08:00 on D-1, orders must not change; (2) profit of three days from Elexon's raw prices."""
import sys, numpy as np, pandas as pd, requests
sys.path.insert(0, "/home/user/desk/phase2/gb"); import fit as F, base as b
S = F.E.S; H = pd.read_parquet(b.B + "H_old.parquet"); o = pd.read_parquet(b.B + "o_old.parquet"); rng = np.random.default_rng(1)
print(H.columns.tolist(), o.shape, o.columns.tolist()[:8])
for d in ("2018-06-20", "2019-11-13", "2021-03-18"):
    d = pd.Timestamp(d); m = d.replace(day=1); J = H.copy()
    cut = (d - pd.Timedelta(days=1) + pd.Timedelta(hours=8)).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None)
    late = J.index >= cut
    for c in ("sip", "mid", "niv", "nimp", "gas", "windo", "dem"):
        if c in J: J.loc[late, c] = rng.permutation(J.loc[late, c].to_numpy()) * 1.5 + 7
    J.loc[J.dd >= d, "da"] = rng.permutation(J.loc[J.dd >= d, "da"].to_numpy()) * 1.5 + 7
    q = S.orders(J, m.strftime("%F"), d.strftime("%F")); ix = q.index.intersection(o.index) if q.index.nlevels == o.index.nlevels else q.index
    k = H.index[H.dd == d]; A = q.loc[q.index.isin(k)] if q.index.nlevels == 1 else q.loc[q.index.get_level_values(0).isin(k)]; B = o.reindex(A.index)
    num = A.select_dtypes("number").columns; print(d.date(), "rows", len(A), "largest change in orders", float((A[num].fillna(0) - B[num].fillna(0)).abs().max().max()))
v = pd.Series(S._fills(H, o), H.index); D = pd.read_csv("../results/daily_older_2017_2021.csv", index_col=0)
for d in ("2018-02-07", "2019-09-24", "2021-01-08"):
    x = pd.DataFrame(requests.get(f"https://data.elexon.co.uk/bmrs/api/v1/balancing/settlement/system-prices/{d}", timeout=60).json()["data"])
    t = pd.Timestamp(d).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None) + pd.to_timedelta((x.settlementPeriod - 1) * 30, unit="min")
    p = pd.Series(x.systemSellPrice.to_numpy(float), t).resample("h").mean(); k = p.index
    print(d, "rebuilt net", round(float((v[k] * (p - H.da[k])).sum() - .5 * v[k].abs().sum()), 2), "file", D.net[d], "MWh", round(float(v[k].abs().sum()), 2))
