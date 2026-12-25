"""Runs the browser engine (docs/battery/js/engine.js) and the Python engine on the same days and compares income.

python test_engine.py [days]     needs node and docs/battery/data/days.json
"""
import json
import subprocess
import sys

import numpy as np
import pandas as pd

from backtest import Battery, Policy, day_plan, inputs
from export import OUT

JS = """
const E = require(process.argv[1]), fs = require('fs'), D = JSON.parse(fs.readFileSync(process.argv[2])), want = new Set(process.argv[3].split(','));
const out = {}, t0 = Date.now();
for (const d of D.days) if (want.has(d.d)) {
  const x = E.unpack(d); x.rho = D.rho[d.d.slice(0, 7)];
  const g = E.runDay(x, {P: 1, E: 2, eta: .93, wear: 10, idCost: 1.5}, {hurdle: 8}, {s: d.s0[0], am: d.s0[1], pm: d.s0[2]});
  out[d.d] = [g.g.da, g.g.id, g.g.response, g.g.reserve, g.g.total];
}
console.log(JSON.stringify({out, ms: (Date.now() - t0) / want.size}));
"""


def main(n=24):
    D = {d["d"]: d for d in json.loads((OUT / "days.json").read_text())["days"]}
    pick = [list(D)[i] for i in np.linspace(0, len(D) - 1, n).astype(int)]
    js = json.loads(subprocess.run(["node", "-e", JS, str(OUT.parent / "js" / "engine.js"), str(OUT / "days.json"), ",".join(pick)],
                                   capture_output=True, text=True, check=True).stdout)
    rows = []
    for d in pick:
        x = day_plan(pd.Timestamp(d), Battery(), Policy(), *D[d]["s0"])
        py = x["da_gbp"].sum() + x["id_gbp"].sum() + x["eac"].sum()
        rows.append((d, py, js["out"][d][-1]))
    t = pd.DataFrame(rows, columns=["day", "python", "browser"])
    t["gap"] = t.browser - t.python
    print(t.round(2).to_string(), f"\n{js['ms']:.0f} ms per day in node")
    mean, worst = abs(t.gap.mean()), t.gap.abs().max()
    print(f"mean gap £{mean:.2f}, worst £{worst:.2f} per day, mean income £{t.python.mean():.0f}")
    assert mean < .02 * t.python.mean(), "engines disagree"


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
