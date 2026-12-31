"""Extra look, made after the unseen period was scored: the same price question with the European gas price taken out.

The TTF front-month series is for private use, so it is read from outside the repository and only the regression results are kept.
    python europe_price.py [ttf.json]"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import model as m
from build import FIXED  # noqa: F401
from score import capability

ROOT = Path(__file__).resolve().parent
SRC = sys.argv[1] if len(sys.argv) > 1 else "/mnt/project-files/politics/data/ttf.json"
SPANS = {"before": slice("2023-10-01", "2025-09-30"), "unseen": slice("2025-10-01", "2026-12-24"), "all": slice("2023-10-01", "2026-12-24")}


def reg(y, X, span):
    z = pd.concat([y.rename("y"), X], axis=1)[span].replace([np.inf, -np.inf], np.nan).dropna()
    A = np.column_stack([np.ones(len(z)), z.iloc[:, 1:]])
    b, tv = m.nw_t(A, z.y)
    res = z.y - A @ b
    return {"n": len(z), "r2": float(1 - res.var() / z.y.var()), **{c: [float(b[i + 1]), float(tv[i + 1])] for i, c in enumerate(z.columns[1:])}}


def main():
    s = pd.DataFrame(json.load(open(SRC))["series"])
    s.index = pd.to_datetime(s.date)
    r = (100 * np.log(s.close).diff()).where(~s.is_roll_day.astype(bool), 0)                  # a roll day compares two different contracts
    t = pd.read_parquet(ROOT / "data" / "table.parquet")
    A, f = pd.read_parquet(ROOT / "data" / "actual.parquet"), pd.read_parquet(ROOT / "data" / "forecast.parquet")
    ttf = r.reindex(t.index).fillna(0)
    lvl = np.log(s.close).reindex(t.index).ffill()
    dl = 100 * np.log(t.sap).diff()
    use = (A.call / capability(t)).reindex(t.index)
    sur = ((A.call - f.call) / 110).reindex(t.index)                                         # tens of million cubic metres
    out = {}
    for nm, sp in SPANS.items():
        base = pd.DataFrame({"ttf": ttf, "ttf_1": ttf.shift(1), "ttf_2": ttf.shift(2)})
        out[nm] = {"without": reg(dl, base, sp), "surprise": reg(dl, base.assign(surprise=sur), sp),
                   "by_source": reg(dl, base.assign(ldz=(A.ldz - f.ldz) / 110, power=(A.power - f.power) / 110, supply=-(A.fixed - f.fixed) / 110), sp),
                   "by_level": reg(dl, base.assign(loose=sur.where(use < .3, 0), used=sur.where(use >= .3, 0)), sp),
                   "forecast": reg(dl, base.assign(change=((f.call - A.call.shift(2)) / 110).reindex(t.index)), sp)}
        v = out[nm]["without"]
        rest = (dl - sum(v[c][0] * base[c] for c in base))[sp]
        rest = rest - rest.mean()                                                            # move not explained by Europe, %
        g = pd.cut(10 * sur[sp], [-np.inf, -20, -10, 0, 10, 20, np.inf])
        out[nm]["move_by_surprise"] = [[str(k), int(x.notna().sum()), round(float(x.mean()), 2)] for k, x in rest.groupby(g, observed=True)]
        gap = 100 * (np.log(t.sap) - lvl)                                                    # UK price against Europe, %
        gap = gap - gap.rolling(61, min_periods=30, center=True).median()                     # against its usual level around that date
        out[nm]["gap"] = reg(gap, pd.DataFrame({"use": 10 * use}), sp)
        g = pd.cut(use[sp], [-1, 0, .1, .2, .3, .5, 1.5])
        out[nm]["gap_by_use"] = [[str(k), int(v.notna().sum()), round(float(v.mean()), 2)] for k, v in gap[sp].groupby(g, observed=True)]
    json.dump(out, open(ROOT / "results" / "europe_price.json", "w"), indent=1)
    for nm in out:
        for k, v in out[nm].items():
            print(nm, k, v if isinstance(v, list) else {a: ([round(q, 2) for q in b] if isinstance(b, list) else round(b, 3)) for a, b in v.items()})


if __name__ == "__main__":
    main()
