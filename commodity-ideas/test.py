"""Score the frozen version of ideas 1 to 4 once on unseen data."""
import json
import pandas as pd
from engine import run, score, TEST_START, TEST_END
from ideas import IDEAS

frozen, out, daily = json.load(open("results/frozen.json")), {}, {}
for name, f in frozen.items():
    v = [tuple(x) if isinstance(x, list) else x for x in f["version"]]
    sig, legs = IDEAS[name][0](*v)
    r = run(sig, legs)
    s = score(r, TEST_START, TEST_END)
    s["net_double_cost_pct"] = round(100 * run(sig, legs, 2.0).net[TEST_START:TEST_END].sum(), 1)
    s["passed"] = bool(s["t"] >= 2 and s["net_double_cost_pct"] > 0 and s["without_best5_pct"] > 0)
    out[name], daily[name] = s, r.net[TEST_START:TEST_END]
json.dump(out, open("results/unseen.json", "w"), indent=1)
pd.DataFrame(daily).round(6).to_csv("results/unseen_daily.csv")
print(pd.DataFrame(out).T.to_string())
