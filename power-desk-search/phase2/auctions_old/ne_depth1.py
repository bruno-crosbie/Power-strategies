"""attribution of the New England book, March 2014 to November 2026 (older, search and used years joined, one continuous run)"""
import ne_fast as Q, numpy as np, pandas as pd
F = Q.load(); A, B = "2014-03", "2026-11"; x = F.settle(F.orders(A, B)); x["year"] = x.month.dt.year; x["moy"] = x.month.dt.month
nm = pd.Series(F.names).reindex(F.ids).fillna("?").values; x["srcn"], x["snkn"] = nm[x.src], nm[x.snk]; x.assign(auction=x.auction.astype(str), month=x.month.astype(str)).to_parquet(f"{Q.N.W}/base_joined.parquet")
def tab(k, name):
    g = x.groupby(k); r = pd.DataFrame(dict(orders=g.size(), fills=g.fill.sum(), mwh=g.mwh.sum(), gross=g.gross.sum(), cost=g.cost.sum(), net=g.net.sum())); r["net_per_mwh"] = r.net / r.mwh
    m = x.assign(k=x[k]).pivot_table(index="month", columns="k", values="net", aggfunc="sum").reindex(pd.period_range(A, B, freq="M")).fillna(0) if isinstance(k, str) else None
    if m is not None and k != "year": r["t"] = [Q.desk.nw_t(m[c], 1) for c in r.index]
    r = r.round(4); r.to_csv(f"results/ne_by_{name}.csv"); print(name); print(r.round(3).to_string()); return r
print("continuous run", {k: v for k, v in F.score(x, A, B)[0].items() if k in ("net", "t", "sharpe", "net_double_cost", "net_ex_best", "worst")})
for a, b in ((A, "2020-09"), ("2020-10", "2024-12"), ("2025-01", B), ("2017-01", B)): r = F.score(x, a, b)[0]; print(a, b, round(r["net"]), round(r["t"], 2), round(r["sharpe"], 2))
y = tab("year", "year"); ys = pd.concat([F.score(x, f"{q}-01" if q > 2014 else A, f"{q}-12" if q < 2026 else B)[1].assign(y=q) for q in range(2014, 2027)]); print(ys.assign(n=ys.gross - ys.cost).groupby("y").n.agg(["min", lambda s: (s > 0).mean(), lambda s: s.mean() / s.std() * 12 ** .5]).round(2).to_string())
tab("moy", "calendar_month"); x["season"] = x.moy.map(lambda m: {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring", 6: "summer", 7: "summer", 8: "summer"}.get(m, "autumn")); tab("season", "season")
tab("cls", "onpeak_offpeak"); tab("rule", "rule"); x["rule_year"] = x.rule + " " + x.year.astype(str); z = x.pivot_table(index="year", columns="rule", values="net", aggfunc="sum").round(0); z.to_csv("results/ne_rule_by_year.csv"); print(z.to_string())
x["months_ahead"] = x.ahead.clip(upper=8); tab("months_ahead", "months_ahead")
x["price_sign"] = np.where(~x.fill, "not filled", np.where(x.price < -1, "paid to hold (price below -$1)", np.where(x.price <= 1, "near zero (within $1)", np.where(x.price < 25, "$1-25", np.where(x.price < 100, "$25-100", "above $100"))))); tab("price_sign", "price")
kind = lambda s: np.where(s.str.startswith("UN."), "generator", np.where(s.str.startswith("LD."), "load node", np.where(s.str.startswith(".Z."), "zone", np.where(s.str.startswith(".H."), "hub", np.where(s.str.startswith(".I."), "interface", "other")))))
x["path_type"] = pd.Series(kind(x.srcn.astype(str)), x.index) + " to " + pd.Series(kind(x.snkn.astype(str)), x.index); tab("path_type", "path_type")
m = F.score(x, A, B)[1]; m["net"] = m.gross - m.cost; m.round(1).to_csv("results/ne_monthly_joined.csv", index_label="month"); w = m.net.nsmallest(10); print(w.round(0)); rows = []
for q in w.index.to_period("M"):
    g = x[(x.month == q) & x.fill].nsmallest(3, "net"); rows += [dict(month=str(q), month_net=round(m.net[q.to_timestamp()]), rule=i.rule, cls=i.cls, source=i.srcn, sink=i.snkn, mw=i.mw, price=round(i.price, 1), payout=round(i.pay, 1), net=round(i.net)) for i in g.itertuples()]
pd.DataFrame(rows).to_csv("results/ne_worst_months.csv", index=False); print(pd.DataFrame(rows).to_string())
n = x[x.fill].net.sort_values(); print("fills", len(n), "share winning", (n > 0).mean(), "top 1% fills net", n.tail(len(n) // 100).sum(), "bottom 1%", n.head(len(n) // 100).sum(), "total", n.sum()); print("months positive", (m.net > 0).mean())
