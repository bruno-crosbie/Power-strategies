"""Second chance on the validation years: simpler inputs and one river at a time. Average error in MW at three days ahead."""
import json

import study as s

rows = []
for river, own in (("river", ["heat_rhone", "heat_garonne"]), ("rhone", ["heat_rhone"]), ("garonne", ["heat_garonne", "low_flow"])):
    d = s.frame()
    if river != "river":
        import pandas as pd
        n = pd.read_pickle(s.DATA / "nuclear.pkl")[river].reindex(pd.date_range("2016-01-01", "2026-10-31"))
        d["y3"] = (n.shift(-3) - n.shift(1)).reindex(d.index)
        d["level_gap"] = (n.shift(1) - n.shift(1).rolling(30, min_periods=15).mean()).reindex(d.index)
    for name, base in (("heat alone", []), ("heat + recent level", ["level_gap"])):
        q = s.years(d, "validate").dropna(subset=own + ["y3", "level_gap"])
        if base:
            a = (q.y3 - s.pred(q, base, s.fit(d, base, "y3"))).abs()
        else:
            a = (q.y3 - s.fit(d.assign(zero=0.0), ["zero"], "y3")[0]).abs()
        b = (q.y3 - s.pred(q, base + own, s.fit(d, base + own, "y3"))).abs()
        rows.append({"river": river, "inputs": name, "without_heat": round(a.mean()), "with_heat": round(b.mean()), "gain_mw": round((a - b).mean(), 1), "t": s.hac_t(a - b)})
        print(rows[-1])
json.dump(rows, open("results/alternatives_validate.json", "w"), indent=1, default=float)
