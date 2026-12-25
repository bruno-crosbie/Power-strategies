"""After the unseen score: is the corn result about petrol? Descriptive only, nothing here is a pass."""
import pandas as pd
import ideas
from engine import load, run, score, TEST_START, TEST_END
legs = {"CORN": 1, "SOYBEAN": -1}
idx = load("CORN").index
f = lambda s: load(s).px.reindex(idx).ffill(limit=5)
z = lambda m: ideas.clip((m - m.rolling(500).mean()) / m.rolling(500).std())
rb, hh, c, sb = f("GASOILINE"), f("GAS_US"), load("CORN").px / 100, f("SOYBEAN") / 100
S = {"frozen rule": z(2.24 * rb - .7 * c - .078 * hh), "petrol alone": z(rb), "corn cheap alone": z(-c), "corn cheap against soybeans, no energy": z(sb / c), "natural gas alone": z(-hh)}
for k, s in S.items():
    r = run(s, legs)
    a, b = score(r, "2006", "2014-12-31"), score(r, TEST_START, TEST_END)
    print(f"{k:40} 2006-14 t {a['t']:5}  2015-24 t {b['t']:5} net/yr {b['net_per_year_pct']}")
r = run(S["frozen rule"], legs)
print((100 * r.net["2006":].groupby(r.net["2006":].index.year).sum()).round(1).to_dict())
print("position mean by year", r.pos["2015":].groupby(r.pos["2015":].index.year).mean().round(2).to_dict())
b = pd.Series(1.0, idx)
print("always long corn, short soybeans", score(run(b, legs), TEST_START, TEST_END)["t"], "always the other way", score(run(-b, legs), TEST_START, TEST_END)["t"])
rows = []
for v in ideas.IDEAS["corn"][1]:
    s, l = ideas.corn(*v); rows.append((str(v), score(run(s, l), "2006", "2014-12-31")["t"], score(run(s, l), TEST_START, TEST_END)["t"]))
print(pd.DataFrame(rows, columns=["version", "t 2006-14", "t 2015-24"]).to_string())
s = run(S["frozen rule"], legs)
print("extra delay of one week", score(run(S["frozen rule"].shift(5), legs), TEST_START, TEST_END)["t"], "| whole 2006-24 t", score(s, "2006", TEST_END)["t"])
print("before the ethanol law, 1990-2005 t", score(s, "1990", "2005-12-31")["t"], "| net/yr", score(s, "1990", "2005-12-31")["net_per_year_pct"])
half = run(S["frozen rule"], legs)
print("2015-19 t", score(half, "2015", "2019-12-31")["t"], "2020-24 t", score(half, "2020", TEST_END)["t"])
