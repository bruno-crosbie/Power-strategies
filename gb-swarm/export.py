"""Data for docs/gb-swarm/. No market prices are written."""
import json, os
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); R = f"{HERE}/results"
NAMES = {"reference": "Combined strategy (reference)", "long_memory": "Long-memory auction model", "gas_link": "Gas system inputs", "niv_density": "Imbalance distribution", "analogue": "Similar past days",
         "shape": "Shape of the day", "continent": "Continental prices", "network": "Network limits", "fleet": "Station and battery behaviour", "sizing": "Risk-based sizing", "flat_index": "Always flat before settlement", "final": "Average of five and the reference"}
L = {k: json.load(open(f"{R}/{k}.json"))["lines"] for k in ("design", "check")}
F, D = json.load(open(f"{R}/fills.json")), pd.read_csv(f"{R}/daily_fills.csv", index_col=0, parse_dates=True)
kept = json.load(open(f"{HERE}/kept.json"))["kept"]
models = [dict(id=i, name=n, kept=i in kept, design=L["design"][i]["sharpe"], design_net=L["design"][i]["net"], sharpe=L["check"][i]["sharpe"], net=L["check"][i]["net"], t=L["check"][i]["t"],
               block=L["check"][i]["block_fill"]["net"]) for i, n in NAMES.items()]
B, H, X = "block revision, block fill", "hourly revision, index fill", "hourly revision, block fill"
years = {}
for w in ("older", "second", "design", "check"):
    for y, v in F[f"{w}|long_memory|{B}"]["by_year"].items():
        years.setdefault(y, 0); years[y] += v
def line(w):
    c = {"four-hour": D[f"{w}|long_memory|{B}"], "hourly": D[f"{w}|long_memory|{H}"], "reference": D[f"{w}|reference|{X}"]}
    d = pd.DataFrame(c).dropna().cumsum().iloc[::3]
    return dict(dates=[f"{i:%Y-%m-%d}" for i in d.index], **{k: [round(v / 1e3, 1) for v in d[k]] for k in d})
fills = [[w, k, F[f"{w}|{m}|{l}"]["net"], F[f"{w}|{m}|{l}"]["sharpe"], F[f"{w}|{m}|{l}"]["t"]] for w in ("older", "second", "design", "check")
         for k, m, l in (("new, hourly at index", "long_memory", H), ("new, hourly, harsher fill", "long_memory", X), ("new, four-hour blocks, harsher fill", "long_memory", B), ("reference, hourly at index", "reference", H), ("reference, hourly, harsher fill", "reference", X))]
os.makedirs(f"{HERE}/../docs/gb-swarm/data", exist_ok=True)
json.dump(dict(models=models, years=[[int(k), v] for k, v in sorted(years.items())], check=line("check"), second=line("second"), fills=fills, pooled={k[7:]: v for k, v in F.items() if k.startswith("pooled")}),
          open(f"{HERE}/../docs/gb-swarm/data/results.json", "w"), separators=(",", ":"))
