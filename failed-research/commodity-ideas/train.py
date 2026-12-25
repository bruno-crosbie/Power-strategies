"""Score every version on training data only and freeze the best of each idea."""
import json
import pandas as pd
from engine import run, score, TRAIN_END
from ideas import IDEAS

frozen, rows = {}, []
for name, (fn, versions, start) in IDEAS.items():
    best = None
    for v in versions:
        sig, legs = fn(*v)
        s = score(run(sig[:TRAIN_END], legs)[:TRAIN_END], start, TRAIN_END)
        rows.append(dict(idea=name, version=str(v), **s))
        if best is None or s["t"] > best[1]["t"]:
            best = (v, s)
    frozen[name] = dict(version=best[0], versions_tried=len(versions), training=best[1])
t = pd.DataFrame(rows)
t.to_csv("results/training.csv", index=False)
json.dump(frozen, open("results/frozen.json", "w"), indent=1)
print(t[["idea", "version", "t", "gross_t", "net_per_year_pct", "sharpe", "days_held"]].to_string())
