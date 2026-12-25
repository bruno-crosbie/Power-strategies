"""Settings chosen on training and validation data only (Oct 2024 to Dec 2025). Writes results/tuning.json."""
import json
from dataclasses import replace

from joblib import Parallel, delayed

from backtest import SPLIT, Battery, Policy, run
from sites import RES

GRID = [dict(hurdle=h, shrink=k) for h in (1.5, 3.0, 5.0, 8.0) for k in (0.0, 0.5, 1.0)]


def main():
    r = Parallel(4)(delayed(run)(Battery(), replace(Policy(), **g), "2024-10-01", "2025-12-31") for g in GRID)
    rows = []
    for g, d in zip(GRID, r):
        rows.append({**g, **{k: round(float(d.loc[a:z, "total"].mean() * 365)) for k, (a, z) in SPLIT.items() if k != "test"},
                     "cycles": round(float(d.cycles.mean()), 2)})
        print(rows[-1])
    best = max(rows, key=lambda x: min(x["train"] / max(y["train"] for y in rows), x["validation"] / max(y["validation"] for y in rows)))
    (RES / "tuning.json").write_text(json.dumps({"grid": rows, "chosen": best, "rule": "highest worst-case rank across training and validation"}, indent=1))
    print("chosen", best)


if __name__ == "__main__":
    main()
