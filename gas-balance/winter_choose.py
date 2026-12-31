"""Choose the storage settings of winter.py on winters 2023/24 and 2024/25, by the average gap between the middle run and real storage,
and the drift by how often real storage stays inside the 9 in 10 range.    python winter_choose.py"""
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import winter as w


def one(a):
    w.PULL, w.FLOOR, w.DRIFT = a
    t = pd.read_parquet(w.ROOT / "data" / "table.parquet")
    T, s = w.temps()
    r = {"pull": a[0], "floor": a[1], "drift": a[2]}
    for y in (2023, 2024):
        s0, e0 = pd.Timestamp(y, 11, 1), pd.Timestamp(y + 1, 3, 31)
        q = w.summary(*w.simulate(t, T, s, s0, e0, range(1976, y), draws=3))
        act = t.storage_stock[s0:e0].values
        r[f"gap{y}"] = round(float(np.abs(np.array(q["stock"]["p50"]) - act).mean()))
        r[f"in{y}"] = round(float(((act >= np.array(q["stock"]["p05"])) & (act <= np.array(q["stock"]["p95"]))).mean()), 2)
    r["score"] = (r["gap2023"] + r["gap2024"]) / 2
    return r


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex:
        out = list(ex.map(one, [(p, f, 0.0) for p in (7.0, 15.0, 30.0, 60.0) for f in (0.2, 0.3, 0.4)] + [(30.0, 0.4, x) for x in (15.0, 30.0, 50.0, 80.0)]))
    d = pd.DataFrame(out).sort_values("score")
    print(d.to_string())
    json.dump(d.to_dict("records"), open(w.ROOT / "results" / "winter_choices.json", "w"), indent=1)
