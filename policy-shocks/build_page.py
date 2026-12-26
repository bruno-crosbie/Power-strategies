"""Builds the private results page. The page draws the gas price, so it is written to the data folder and not to this public repository.
Usage: python build_page.py DATA_DIR OUT.html"""
import json, sys, pandas as pd
from pathlib import Path
here = Path(__file__).parent; D = Path(sys.argv[1])
s = json.load(open(here / "results/summary.json")); c = json.load(open(here / "results/checks.json"))
t = pd.read_csv(here / "results/trades.csv"); ev = pd.read_csv(here / "events.csv", keep_default_na=False)
p = pd.DataFrame(json.load(open(D / "ttf.json"))["series"]); p.index = pd.to_datetime(p.date); w = p.close.resample("W-FRI").last().dropna()
data = dict(price=[[str(d.date()), round(v, 1)] for d, v in w.items()], today=str(p.index[-1].date()),
    marks=[[r.date, r.rule, r.event] for r in ev.itertuples() if r.rule in ("supply_cut", "gas_intervention")],
    trades=[[r.rule, r.event_date, r.event, round(r.net * 100, 1), r.period] for r in t[t.net.notna()].itertuples()],
    rules={k: dict(n=v["all"]["n"], mean=v["all"]["mean"] * 100, dev=v["development"]["mean"] * 100, nd=v["development"]["n"], uns=v["unseen"]["mean"] * 100, nu=v["unseen"]["n"], hit=v["all"]["hit"] * 100, rand=v["all"]["placebo_mean"] * 100, p=v["all"]["p"], ok=all(v["pass"])) for k, v in s.items()},
    react=c["reaction_function"]["gas_intervention"],
    events=[[r.date, r.region, r.event, r.rule, r.checked, r.source] for r in ev.sort_values("date").itertuples()])
Path(sys.argv[2]).write_text((here / "page_template.html").read_text().replace("/*DATA*/null", json.dumps(data).replace("</", "<\\/")))
