"""Builds docs/power-desk/data/results.json from the stored results of both phases. Run: python3 power-desk-search/build.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "common"))
import desk
P2 = os.path.join(HERE, "phase2"); OUT = os.path.join(HERE, "..", "docs", "power-desk", "data", "results.json")
rd = lambda n: pd.read_csv(os.path.join(HERE, "results", n + ".csv"), index_col=0, parse_dates=True)
p2 = lambda n, **k: pd.read_csv(os.path.join(P2, n + ".csv"), **k)
net = lambda d: d.gross - d.cost
for f in ("grade.py", "book.py"): subprocess.run([sys.executable, os.path.join(P2, f)], check=True, stdout=subprocess.DEVNULL)
js = lambda n: json.load(open(os.path.join(P2, "results", n)))
c = lambda v, d=2: None if v is None or not np.isfinite(v) else round(float(v), d)

# ---- summary table. t-statistics are read from the series where one is stored
ny = net(rd("ny_congestion_neutral_locked")); ny_out = net(rd("ny_zone_hour_book_locked"))
gold = p2("gb/results/daily_older_2017_2021", index_col=0, parse_dates=True); g23 = p2("gb/results/daily_2023_2026", index_col=0, parse_dates=True)
ver = p2("gb/results/versions_size").set_index(["version", "period", "mw"]); fr = ver.loc["frozen"]
ne = p2("auctions_old/results/ne_monthly_joined", index_col=0, parse_dates=True); nef = rd("ne_ftr_forward_locked"); ca = rd("crr_follow_locked")
nysz = p2("newyork/results/size_after_impact").set_index(["method", "cap", "impact_case", "period"]).loc["whole book scaled"]
mo = p2("miso/results/daily_older_2012_2017"); mu = p2("miso/results/daily_used_2025_26"); mimp = p2("miso/results/older_size_after_impact")
tr = p2("auctions_new/results/transfer_scores").set_index(["market", "rule"])
T = lambda x, l=5: c(desk.nw_t(x, l))
nyfull = nysz.loc[(50, "middle", "2025-26")] if (50, "middle", "2025-26") in nysz.index else None
table = [
    dict(n="GB auction to cash-out", old=T(gold.net), oldp="2017–21", new=T(g23.net["2026":]), newp="2026", imp=c(fr.loc[("2026 used", 10)].t, 1), size="10 MW, about £79k a year on 2023–25", v="Best candidate", k="good"),
    dict(n="New England transmission rights", old=T(ne.net["2014-03":"2020-09"], 1), oldp="2014–20", new=T(ne.net["2025":], 1), newp="2025–26", imp=T(ne.net["2025":], 1), size="1,300 MW of rights, $433k a year in 2025–26", v="Not settled", k="mid"),
    dict(n="California transmission rights", old=None, oldp="no data", new=T(net(ca), 1), newp="2025–26", imp=1.8, size="Frozen size is the limit", v="Not settled", k="mid"),
    dict(n="New York zone spreads", old=None, oldp="none left", new=T(ny), newp="2025–26", imp=c(1.1), size="20 MW at most", v="Not settled, no profit in 2026", k="mid"),
    dict(n="New York zones, outright", old=None, oldp="none left", new=T(ny_out), newp="2025–26", imp=None, size="Not measured", v="Not settled", k="mid"),
    dict(n="MISO node spreads, rebuilt", old=T(mo.net), oldp="2012–17", new=T(mu.net), newp="2025–26", imp=.1, size="None on 2025–26 margins", v="Real, then faded", k="bad"),
    dict(n="Rights rules in SPP and MISO", old=c(tr.loc[("spp", "ne_book")].t, 1), oldp="SPP 2015–24", new=c(tr.loc[("miso", "ne_book")].t, 1), newp="MISO 2023–24", imp=c(tr.loc[("miso", "ne_book")].t, 1), size="None", v="Loses", k="bad"),
]

# ---- GB
wk = lambda s, b: [round(float(v)) for v in (b + s.cumsum()).iloc[::7]]
a, b = gold.net, pd.concat([p2("gb/results/daily_2022_q4", index_col=0, parse_dates=True), g23]).net; e = a.sum()
dates = [f"{d:%Y-%m-%d}" for d in a.index[::7]] + [None] + [f"{d:%Y-%m-%d}" for d in b.index[::7]]
gb = dict(dates=dates, cum=wk(a, 0) + [None] + wk(b, e), split=["2022-10-01", "2026-01-01"],
          years=[dict(x=str(r.year), v=c(r.per_mwh_first_price), t=c(r.t_first_price, 1), k="search" if r.status == "search" else "unseen") for r in p2("gb/results/by_year_all").itertuples()],
          who=[dict(x=n, v=c(r.value_per_mwh_gross)) for n, r in zip(["Generators", "Suppliers", "Traders without assets"], p2("gb/results/who_pays").itertuples())],
          abl=[dict(x=l, v=c(p2("gb/results/ablation").set_index("removed").t[k], 1)) for l, k in (("Nothing removed", "nothing (frozen rule)"), ("Morning outcomes", "outcomes to 08:00 this morning"), ("Wind forecast", "wind forecast"), ("Demand forecast", "demand forecast"),
               ("Past auction prices", "past auction prices"), ("Embedded solar and wind", "embedded solar and wind forecast"), ("Price-dependent curve", "auction price itself (no price curve)"), ("All forecasts", "all forecasts"))],
          size=[dict(mw=int(m), a=round(fr.loc[("2023-25", m)].net_per_year), ta=c(fr.loc[("2023-25", m)].t, 1), b=round(fr.loc[("2026 used", m)].net_per_year), tb=c(fr.loc[("2026 used", m)].t, 1)) for m in (1, 5, 10, 15, 20, 30, 40, 50)],
          block=[dict(x=x, v=c(r.net_per_mwh)) for x, r in zip(["23–03", "03–07", "07–11", "11–15", "15–19", "19–23"], p2("gb/results/by_block").query("period=='2023-25'").itertuples())])

# ---- rights
yr = p2("auctions_old/results/ne_by_year"); ah = p2("auctions_old/results/ne_by_months_ahead")
who = p2("auctions_old/results/ne_who_by_class").set_index("klass")
rights = dict(years=[dict(x=str(r.year), v=round(r.net / 1e3), k="unseen" if r.year < 2020 or r.year > 2024 else "search") for r in yr.itertuples()],
              ahead=[dict(x="Next" if r.months_ahead == 0 else f"{r.months_ahead}{'+' if r.months_ahead == 8 else ''}", v=c(r.net_per_mwh, 3), t=c(r.t, 1)) for r in ah.itertuples()],
              who=[dict(x=n, v=c(who.net[k] / 1e6, 1)) for n, k in (("Trading firms", "trading firms"), ("Generation owners", "generation owners"), ("Suppliers and utilities", "retail suppliers and utilities"))],
              ca=[dict(x="As scored", a=136, b=746, t=2.92), dict(x="Low impact", a=-3, b=583, t=1.91), dict(x="High impact", a=-185, b=371, t=.60)],
              spp=[dict(n=n, spp=round(tr.loc[("spp", k)].net / 1e3), ts=c(tr.loc[("spp", k)].t, 1), mi=round(tr.loc[("miso", k)].net / 1e3), tm=c(tr.loc[("miso", k)].t, 1)) for n, k in (("New England book", "ne_book"), ("New England, later months only", "ne_forward"), ("California rule", "ca_follow"))])

# ---- New York
w = rd("ny_congestion_neutral_orders"); v2 = p2("newyork/results/daily_v2", index_col=0, parse_dates=True)["2025":]
zones = ["WEST", "GENESE", "CENTRL", "NORTH", "MHK VL", "CAPITL", "HUD VL", "MILLWD", "DUNWOD", "N.Y.C.", "LONGIL"]
full = ["West", "Genesee", "Central", "North", "Mohawk Valley", "Capital", "Hudson Valley", "Millwood", "Dunwoodie", "New York City", "Long Island"]
Q = w[[f"{z}|{h}" for z in zones for h in range(24)]].iloc[-120:]
per = ["2016-21", "2022-24", "2025", "2026"]
newyork = dict(dates=[f"{d:%Y-%m-%d}" for d in ny.index[::7]], scored=wk(ny, 0), after=wk(v2.net_middle.reindex(ny.index).fillna(0), 0), zones=full, days=[f"{d:%Y-%m-%d}" for d in Q.index], orders=Q.to_numpy(int).tolist(), pnl=ny.loc[Q.index].round().tolist(),
               size=[dict(mw=int(m), r=[[round(nysz.loc[(m, "middle", p)].net / 1e3), c(nysz.loc[(m, "middle", p)].t, 1)] for p in per]) for m in (5, 10, 20, 30, 40)],
               central=[dict(x=x, v=v) for x, v in (("2004–09", 553), ("2010–15", 703), ("2016–21", 431), ("2022–24", 539), ("2025", 64), ("2026", 7))])

my = p2("miso/results/all_years")
miso = [dict(x=str(int(r.year)), v=c(r.net_per_mwh), t=c(r.t, 1), k={"unseen": "unseen", "chosen on": "search", "confirm": "search"}.get(r.use, "used")) for r in my.itertuples() if str(r.year).isdigit()]
if miso[-1]["x"] < "2025":
    u = mu.assign(y=mu.date.str[:4]).groupby("y"); miso += [dict(x=y, v=c(d.net.sum() / d.mwh.sum()), t=T(d.net), k="used") for y, d in u]
trials = sum(sum(1 for _ in open(os.path.join(r, f))) - 1 for r, _, fs in os.walk(HERE) for f in fs if f == "trials.csv")
json.dump(dict(updated="26 December 2026", table=table, grades=js("grades.json"), gb=gb, rights=rights, ny=newyork, miso=miso, book=js("book_after_impact.json"), trials=trials), open(OUT, "w"), separators=(",", ":"), allow_nan=False)
print(os.path.getsize(OUT), "bytes;", trials, "logged versions")
for r in table: print(r["n"], r["old"], r["new"], r["imp"])
print(miso[-3:], gb["size"][2], newyork["size"][2], nyfull)
