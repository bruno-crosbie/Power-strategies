"""leak test on older years: orders for eight months rebuilt with later files removed. Counts orders only; no profit."""
import ne_old as N, pandas as pd
D = N.OldData("2020-09-30"); bad = 0
for m in ("2014-03", "2014-11", "2015-08", "2016-05", "2017-02", "2018-07", "2019-12", "2020-06"):
    M = pd.Period(m); c = N.OldData((M - 1).to_timestamp() + pd.Timedelta(days=4), auction_cut=M - 1)
    # prices are needed for month M only at settlement; later-month orders need fills of earlier auctions, all before M
    a, b = (N.orders(d, m, m)["ne_ftr_book"].sort_values(["auction", "cls", "src", "snk", "rule"]).reset_index(drop=True) for d in (D, c))
    a, b = (x[x.auction == M].reset_index(drop=True) for x in (a, b)); same = a.equals(b); bad += not same; print(m, len(a), len(b), "same" if same else "DIFFERENT", flush=True)
print("failures", bad)
