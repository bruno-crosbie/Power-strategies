"""Trades T1 to T3 of RULES.md. Prints development, then the test with the word test."""
import json
import sys
import numpy as np
import pandas as pd
from data import DATA
from nuclear import tstat
import prices as P


def signals():
    fc = pd.read_parquet(DATA / "nuclear_fc.parquet"); a = fc[fc.h <= 14].pivot(index="dec", columns="h", values="N2") / 1000
    rev = pd.Series(np.nan, a.index)
    for i in range(1, len(a)):                              # same 13 calendar weeks, seen this week and last week
        rev.iloc[i] = (a.iloc[i, :13].values - a.iloc[i - 1, 1:14].values).mean()
    df = P.deficits(); dh = (df.nord + df.alps).diff().reindex(rev.index)
    s = pd.DataFrame({"T1": -rev, "T2": dh}); s["T3"] = -rev * 13 * 168 / 1000 + dh
    sd = s.expanding(52).std().shift(1)
    return (s / sd).clip(-2, 2), s


def run():
    z, raw = signals(); out = {}
    f = pd.read_parquet(DATA / "gbfwd.parquet").set_index("week")
    spark = f.power - (f.gas / 100 / .0293071) / .5         # p/therm to GBP/MWh of gas, 50% plant
    for k in ("T1", "T2"):
        x = z[k].dropna(); m = x.index + pd.Timedelta(days=4)                  # Monday after the Thursday
        r = (spark.shift(-1) - spark).reindex(m).values
        q = pd.PeriodIndex(m, freq="Q") != pd.PeriodIndex(m + pd.Timedelta(days=7), freq="Q")      # quoted quarter may change
        d = pd.DataFrame({"pos": x.values, "ret": np.where(q, np.nan, r)}, x.index).dropna()
        d["cost"] = .5 * d.pos.diff().abs().fillna(d.pos.abs()); out[k] = d
    t = pd.DataFrame(json.load(open(DATA / "ttf_front.json"))["series"]); t["date"] = pd.to_datetime(t.date); t = t.set_index("date"); c = t[[k for k in ("close", "price", "value", "ttf") if k in t][0]].astype(float)
    dr = c.diff(); dr[t.is_roll_day.astype(bool)] = 0; cum = dr.fillna(0).cumsum(); x = z.T3.dropna(); rows = []
    for d, p in x.items():
        i = c.index.searchsorted(d, side="right")            # Friday close, then five trading days
        if i + 5 < len(c) and i > 0: rows.append((d, p, cum.iloc[i + 5] - cum.iloc[i]))
    d = pd.DataFrame(rows, columns=["dec", "pos", "ret"]).set_index("dec"); d["cost"] = .1 * d.pos.diff().abs().fillna(d.pos.abs()); out["T3"] = d
    return out


def table(out, a, b):
    r = []
    for k, d in out.items():
        x = d[a:b]; n = x.pos * x.ret - x.cost
        r.append({"rule": k, "weeks": len(x), "gross": (x.pos * x.ret).sum(), "net": n.sum(), "t": tstat(n.values, 2), "won": (n > 0).mean()})
    return pd.DataFrame(r).set_index("rule").round(2)


if __name__ == "__main__":
    o = run(); print({k: (str(v.index[0].date()), str(v.index[-1].date())) for k, v in o.items()}); print("development\n", table(o, "2018", "2024-12-31"))
    if "test" in sys.argv: print("TEST\n", table(o, "2025", "2027")); pd.concat(o, names=["rule"]).to_parquet(DATA / "trades.parquet")
