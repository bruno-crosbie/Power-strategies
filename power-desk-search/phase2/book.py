"""Combined book after own price impact, 2025-26 by month. Descriptive: every desk kept, none picked.
Sizes: New York impact-aware version (middle impact), MISO rebuilt rule less $0.08/MWh, New England book, California less $0.11/MWh, GB 10 MW on final prices.
Equal risk: each desk divided by its monthly volatility in 2023-24 (GB 2024-25), measured the same way."""
import os, sys, json, numpy as np, pandas as pd
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + "/../common"); import desk
def r(p, c): return pd.read_csv(f"{H}/{p}", index_col=c, parse_dates=[c])
M = lambda s: s.resample("MS").sum()
ny = M(r("newyork/results/daily_v2.csv", "date").net_middle)
mi = pd.concat([r("miso/results/daily_search_2018_2024.csv", "date"), r("miso/results/daily_used_2025_26.csv", "date")]); mi = M(mi.net - .08 * mi.mwh)
ne = r("auctions_old/results/ne_monthly_joined.csv", "month").net
ca = pd.read_csv(f"{H}/auctions_old/results/ca_monthly.csv"); ca.index = pd.to_datetime(ca.month.astype(str), format="%Y%m"); ca = ca.net - .111 * ca.mwh
gb = M(r("gb/results/versions_daily.csv", "dd").frozen_10MW)
D = {"New York": ny, "MISO": mi, "New England": ne, "California": ca, "GB": gb}
v = {k: s["2024":"2025"].std() if k == "GB" else s["2023":"2024"].std() for k, s in D.items()}
X = pd.DataFrame({k: s.loc[("2026" if k == "GB" else "2025"):"2026-11"] for k, s in D.items()}).loc["2025":"2026-11"]
Z = X / pd.Series(v); B = Z.sum(axis=1)
out = dict(months=[f"{d:%Y-%m}" for d in X.index], money={k: [None if pd.isna(a) else round(a) for a in X[k]] for k in X}, units={k: [None if pd.isna(a) else round(a, 2) for a in Z[k]] for k in Z},
           t=round(desk.nw_t(B, 1), 2), sharpe=round(B.mean() / B.std() * 12 ** .5, 2), wins=int((B > 0).sum()), n=len(B),
           desk={k: dict(net=round(X[k].sum()), t=round(desk.nw_t(X[k].dropna(), 1), 2), y25=None if k == "GB" else round(X[k]["2025"].sum()), y26=round(X[k]["2026"].sum())) for k in X},
           corr=round(float(Z.corr().where(~np.eye(5, dtype=bool)).stack().mean()), 2), h26=dict(t=round(desk.nw_t(B["2026"], 1), 2), wins=int((B["2026"] > 0).sum())))
json.dump(out, open(f"{H}/results/book_after_impact.json", "w"))
print({k: a for k, a in out.items() if k not in ("months", "money", "units")}); print(B.round(1).tolist())
