"""Builds docs/power-desk/data/results.json from the stored daily results. Run: python3 power-desk-search/build.py"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "common"))
import desk
R = os.path.join(HERE, "results"); OUT = os.path.join(HERE, "..", "docs", "power-desk", "data", "results.json")
rd = lambda n: pd.read_csv(os.path.join(R, n + ".csv"), index_col=0, parse_dates=True)
has = lambda n: os.path.exists(os.path.join(R, n + ".csv"))

# name, file, unit, monthly auction, verdict, one line
S = [
    ("New York zone spreads", "ny_congestion_neutral_locked", "$", 0, "pass", "Passed. Trade at half size or less."),
    ("New York zones, outright", "ny_zone_hour_book_locked", "$", 0, "lead", "Missed the mark by 0.05. Exposed to the overall price level."),
    ("GB auction to cash-out", "auction_cashout_locked", "£", 0, "lead", "One year of data. Profit per MWh matched the search years."),
    ("GB auction to cash-out, with revision", "auction_cashout_plus_locked", "£", 0, "lead", "The added intraday trade contributed little in 2026."),
    ("New England transmission rights", "ne_ftr_book_locked", "$", 1, "lead", "December 2025 made 41% of the profit."),
    ("New England rights, later months", "ne_ftr_forward_locked", "$", 1, "lead", "Part of the book above, so not a separate result."),
    ("MISO node spreads, blended", "miso_ridge_ml_live_locked", "$", 0, "fail", "Passed as scored (t 3.4). Fails once untradeable nodes are removed."),
    ("MISO node spreads, price history", "miso_ridge_ens_live_locked", "$", 0, "fail", "Same fault: t 3.1 as scored, lower on tradeable nodes."),
    ("California transmission rights", "crr_follow_locked", "$", 1, "lead", "Closest of the auction trades. $0.29/MWh in both periods; most came in 2026."),
]
SEARCH = {"ny_congestion_neutral_locked": 4.1, "ny_zone_hour_book_locked": 4.1, "auction_cashout_locked": 3.7, "auction_cashout_plus_locked": 5.4, "ne_ftr_book_locked": 6.0,
          "ne_ftr_forward_locked": 4.6, "miso_ridge_ml_live_locked": 6.2, "miso_ridge_ens_live_locked": 5.1, "crr_follow_locked": 3.4}
rows = []
for n, f, u, m, v, note in S:
    f0 = f.replace("_live_locked", "_live") if "live" in f else f
    if not has(f0 + ("" if f0.endswith("locked") else "_locked")): continue
    d = rd(f0 + ("" if f0.endswith("locked") else "_locked"))
    s = desk.score(d, lags=1, best=1, freq="MS") if m else desk.score(d, start="2026-01-01" if u == "£" else "2025-01-01", end="2026-12-16" if "miso" in f else "2026-12-23")
    if v is None:
        v = "pass" if s["passes"] else "lead" if s["t"] >= 2 and s["net"] > 0 else "fail"
        note = {"pass": "Passed.", "lead": "Profitable, below the mark.", "fail": "Did not hold up on the locked data."}[v]
    rows.append(dict(name=n, unit=u, t=round(s["t"], 2), search=SEARCH[f], net=round(s["net"]), per=round(s["net_per_mwh"], 2), dbl=round(s["net_double_cost"]), exbest=round(s["net_ex_best"]),
                     h1=round(s["half1"]), h2=round(s["half2"]), worst=round(s["worst"]), verdict=v, note=note, key=f, per_unit="per MW" if u == "£" else ""))
rows.sort(key=lambda r: -r["t"])

# New York: as scored, and at half size with own price impact of $0.50/MWh per 50 MW
b = rd("ny_congestion_neutral_locked"); w = rd("ny_congestion_neutral_orders"); q = w.to_numpy(float)
net = b.gross - b.cost; half = net / 2 - ((q / 2) ** 2 / 50 * 0.5).sum(1)
wk = lambda x: x.cumsum()[::7]
size = []
for k in (1, .5, .25):
    z = net * k - ((q * k) ** 2 / 50 * 0.5).sum(1); size.append(dict(cap=round(50 * k, 1), year=round(z.mean() * 365), t=round(desk.nw_t(z), 2), worst=round(z.min())))
zones = ["WEST", "GENESE", "CENTRL", "NORTH", "MHK VL", "CAPITL", "HUD VL", "MILLWD", "DUNWOD", "N.Y.C.", "LONGIL"]
full = ["West", "Genesee", "Central", "North", "Mohawk Valley", "Capital", "Hudson Valley", "Millwood", "Dunwoodie", "New York City", "Long Island"]
Q = w[[f"{z}|{h}" for z in zones for h in range(24)]].iloc[-120:]
ny = dict(dates=[f"{d:%Y-%m-%d}" for d in wk(net).index], scored=wk(net).round().tolist(), half=wk(half).round().tolist(), size=size, zones=full,
          days=[f"{d:%Y-%m-%d}" for d in Q.index], orders=Q.to_numpy(int).tolist(), pnl=net.loc[Q.index].round().tolist(),
          by_year={str(y): round(v) for y, v in net.groupby(net.index.year).sum().items()},
          search={"2015": 1212, "2016": 612, "2017": 627, "2018": 1015, "2019": 624, "2020": 599, "2021": 1916, "2022": 2430, "2023": 554, "2024": 440})

g = pd.concat([rd("auction_cashout_2023_2025"), rd("auction_cashout_locked")]) if has("auction_cashout_2023_2025") else rd("auction_cashout_locked")
gn = g.gross - g.cost
gb = dict(dates=[f"{d:%Y-%m-%d}" for d in wk(gn).index], cum=wk(gn).round().tolist(), lock="2026-01-01",
          years=[dict(y=str(y), per=round((v.gross - v.cost).sum() / v.mwh.sum(), 2), t=round(desk.nw_t(v.gross - v.cost), 1)) for y, v in g.groupby(g.index.year)],
          size=[dict(mw=1, net=15390, t=2.3), dict(mw=10, net=130529, t=1.96), dict(mw=20, net=209111, t=1.59), dict(mw=40, net=210434, t=.81)])

m = rd("book_monthly"); B = m["book"]
book = dict(months=[f"{d:%Y-%m}" for d in m.index], desks=[c for c in m if c != "book"], values={c: [None if pd.isna(v) else round(v, 2) for v in m[c]] for c in m},
            t=round(desk.nw_t(B, 1), 2), sharpe=round(B.mean() / B.std() * 12 ** .5, 2), wins=int((B > 0).sum()), n=len(B),
            corr=round(float(m.drop(columns="book").corr().where(~np.eye(m.shape[1] - 1, dtype=bool)).stack().mean()), 2),
            desk_t={c: round(desk.nw_t(m[c].dropna(), 1), 2) for c in m if c != "book"})
json.dump(dict(updated="25 December 2026", rows=rows, ny=ny, gb=gb, book=book), open(OUT, "w"), separators=(",", ":"))
print(os.path.getsize(OUT), len(rows)); print(pd.DataFrame(rows)[["name", "t", "net", "per", "verdict"]].to_string()); print(book["t"], book["sharpe"], book["wins"], book["n"], book["corr"], book["desk_t"]); print(size, gb["years"])
