"""Data files of three research pages, from the committed results. No market price is written, only returns and scores.

  python site/build_research.py     writes results.json into docs/political-shocks, docs/bill-support and docs/spreads
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
read = lambda p: list(csv.DictReader(open(ROOT / p, encoding="utf-8")))
load = lambda p: json.loads((ROOT / p).read_text())
pct = lambda v: round(100 * float(v), 2)


def write(page, d):
    f = ROOT / "docs" / page / "results.json"
    f.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
    print(f.relative_to(ROOT), f.stat().st_size)


def close(a, b, what):
    assert abs(a - b) < 0.01, (what, a, b)


# political responses
s, t = load("policy-shocks/results/summary.json"), [r for r in read("policy-shocks/results/trades.csv") if r["status"] == "traded"]
names = {"supply_cut": "Buy gas after a supply cut", "gas_intervention": "Sell gas after a rescue", "stock_release": "Sell crude after a stock release",
         "net_zero": "Oppose net zero news", "windfall": "Sell taxed generators"}
rules = []
for k, n in names.items():
    x = [r for r in t if r["rule"] == k]
    v = [pct(r["net"]) for r in x]
    dev, new = ([pct(r["net"]) for r in x if (r["period"] == "development") == q] for q in (True, False))
    mean = lambda z: round(sum(z) / len(z), 1)
    close(sum(dev) / len(dev), 100 * s[k]["development"]["mean"], k)
    rules.append(dict(name=n, n=len(v), won=round(100 * sum(q > 0 for q in v) / len(v)), p=round(100 * s[k]["all"]["p"]), mean=mean(v), dev=mean(dev), new=mean(new),
                      dots=[dict(v=pct(r["net"]), l=f"{r['event_date']}, {r['region']}: {r['event']}", u=r["period"] != "development") for r in x]))
ev = [dict(d=e["date"], r=e["region"], e=e["event"], k=e["rule"], c=e["checked"], s=e["source"]) for e in read("policy-shocks/events.csv")]
write("political-shocks", dict(rules=rules, react=[round(100 * r["share"]) for r in load("policy-shocks/results/reaction.json")], events=sorted(ev, key=lambda e: e["d"])))

# UK and EU bill support
s, t = load("bill-support-split/results/summary.json"), [r for r in read("bill-support-split/results/trades.csv") if r["status"] == "traded"]
legs = [("main", "Main trade, rates and shares"), ("rates", "Sell gilts, buy bunds"), ("shares", "Buy FTSE 250, sell Euro Stoxx 50"), ("sterling", "Sell sterling, buy euro"),
        ("gas", "Buy UK gas, sell Dutch gas"), ("suppliers", "Buy Centrica, sell E.ON")]
out = []
for k, n in legs:
    x = [r for r in t if r[k] not in ("", "nan")]
    if k in ("sterling", "gas", "suppliers"):
        x = [r for r in x if r["family"] == "A"]
    a = s[k]["all"]
    close(sum(pct(r[k]) for r in x) / len(x), 100 * a["mean"], k)
    out.append(dict(name=n, n=a["n"], won=round(100 * a["hit"]), mean=round(100 * a["mean"], 2), p=a["p"], new=round(100 * s[k]["unseen"]["mean"], 2),
                    dots=[dict(v=pct(r[k]), l=f"{r['date']}, {r['where']}: {r['event']}", u=r["date"] >= "2024") for r in x]))
ev = [dict(d=e["date"], r=e["where"], e=e["event"], k="Bill support" if e["family"] == "A" else "Election", c=e["checked"], s=e["source"]) for e in read("bill-support-split/events.csv")]
write("bill-support", dict(legs=out, support=dict(n=s["rates"]["A"]["n"], mean=round(100 * s["rates"]["A"]["mean"], 2), p=s["rates"]["A"]["p"],
                                                 dots=[dict(v=pct(r["rates"]), l=f"{r['date']}, {r['where']}: {r['event']}", u=r["date"] >= "2024") for r in t if r["family"] == "A"]), events=sorted(ev, key=lambda e: e["d"])))

# crack and spark spreads
c, g, d, p = (load(f"spreads/results/{n}.json") for n in ("crack_unseen", "spark_unseen", "diagnose", "gas_plant_value"))
day = read("spreads/results/crack_unseen_daily.csv")
line = {k: [] for k in "AI"}
tot = dict.fromkeys("AI", 0.0)
dates = []
for i, r in enumerate(day):
    for k in tot:
        tot[k] += float(r[k] or 0)
    if i % 10 == 0 or i == len(day) - 1:
        dates.append(r[""])
        for k in tot:
            line[k].append(round(100 * tot[k], 2))
close(line["A"][-1], 100 * c["A"]["net"], "A")
close(line["I"][-1], 100 * c["I"]["net"], "I")
nm = dict(A="Buy the crack when low", I="Always hold the crack", D="Petrol against diesel", F="Refinery runs", E="Crack trend", B="Tight tanks", C="Crack curve", G="Sell dear next-day power (US)", H="Gas cost anchor (GB)")
rows = [dict(name=nm[k], train=round(x["train_t"], 2), t=round(x["t"], 2), ok=bool(x["passed"])) for k, x in {**c, **g}.items()]
assert len(rows) == 9
write("spreads", dict(rules=sorted(rows, key=lambda r: -r["t"]), dates=dates, low=line["A"], hold=line["I"], years=[[y, round(100 * v, 1)] for y, v in d["A unseen by year"].items()],
                      windows=list(d["unseen t by averaging window, buy only"].items()), plant=[[y, round(v["day_ahead_gbp_per_kw"]), v["mean_clean_spark"], round(100 * v["share_from_best_10pct_days"])] for y, v in p["base"].items()]))
