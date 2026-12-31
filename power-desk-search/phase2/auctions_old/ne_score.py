"""the single older-year score of PLAN.md, parts A and B"""
import json, ne_old as N, pandas as pd
D = N.OldData("2020-09-30"); O = N.orders(D, "2014-03", "2020-09"); out = {}
f = lambda r: {k: (v if isinstance(v, (dict, bool, int)) else round(float(v), 4)) for k, v in r.items()}
for n, a in (("ne_ftr_book", "2014-03"), ("ne_ftr_forward", "2019-12")):
    x = N.settle(D, O[n]); x.assign(auction=x.auction.astype(str), month=x.month.astype(str)).to_parquet(f"{N.W}/{n}_older.parquet")
    m = N.monthly(x, a, "2020-09"); m["net"] = m.gross - m.cost; m.round(2).to_csv(f"results/{n}_older_monthly.csv", index_label="month")
    sc = lambda d: f(N.desk.score(d, lags=1, best=1, freq="MS")); out[n] = {"all": sc(m)}
    if n == "ne_ftr_book": out[n]["2017-01 to 2020-09"] = sc(m["2017":]); out[n]["2014-03 to 2016-12"] = sc(m[:"2016"])
json.dump(out, open("results/ne_older_score.json", "w"), indent=1); print(json.dumps(out, indent=1))
