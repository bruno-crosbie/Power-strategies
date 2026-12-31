"""frozen rules on first-phase years with the duplicate-row fault corrected (2019-20 files), and again as first scored.
Writes every order with its settlement for the depth work. 2025-26 was already scored once by the lead and is 'used'."""
import json, ne_old as N, pandas as pd
S, desk = N.S, N.desk; out = {}
for tag, d in (("corrected", f"{N.W}/joint"), ("as_first_run", N.NEW)):
    D = S.Data(d, "2026-11-30"); O = S._orders(D, "2020-10-01", "2026-11-30")
    for n, o in O.items():
        x = S.settle(D, o[o.month.isin([m for m in D.full])]); x["net"] = x.gross - x.cost
        if tag == "corrected": x.assign(auction=x.auction.astype(str), month=x.month.astype(str)).to_parquet(f"{N.W}/{n}_joint.parquet")
        m = N.monthly(x, "2020-10", "2026-11"); m["net"] = m.gross - m.cost
        if tag == "corrected": m.round(2).to_csv(f"results/{n}_2020_2026_monthly.csv", index_label="month")
        for p, a in (("search 2020-10..2024-12", m[:"2024"]), ("locked, used 2025-01..2026-11", m["2025":]), ("all", m)):
            r = desk.score(a, lags=1, best=1, freq="MS"); out[f"{n} | {tag} | {p}"] = dict(net=round(r["net"]), t=round(float(r["t"]), 2), sharpe=round(float(r["sharpe"]), 2), net_per_mwh=round(float(r["net_per_mwh"]), 4))
    print(tag, flush=True)
json.dump(out, open("results/ne_corrected.json", "w"), indent=1)
for k, v in out.items(): print(k, v)
