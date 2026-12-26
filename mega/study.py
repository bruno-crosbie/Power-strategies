"""Choices on October 2022 to December 2024, then the two scores. Rules in RULES.md.

  python study.py choose     tries the listed options in order, writes results/choices.json and adds every run to results/trials.csv
  python study.py score      2025 to 2026, with the saved choices, once
  python study.py older      October 2017 to September 2020, once
"""
import csv, json, os, pickle, sys
import numpy as np, pandas as pd
import model as M
from fetch import DATA

RES = f"{M.HERE}/results"
os.makedirs(RES, exist_ok=True)
A, B, MW = "2022-10-01", "2024-12-31", 10
HALF = "2023-11-15"
KINDS = {"none": (), "weather": tuple(M.WX["A"]), "stack": ("stack",)}
START = {"new": "2022-09-01", "old": "2017-10-01"}
END = {"new": "2026-12-23", "old": "2020-09-30"}


def table(k="new"):
    return pd.read_parquet(f"{DATA}/table_{k}.parquet")


def auction_forecast(H, extra, k="new", upto=None):
    """Stage 1 is the slow part, so it is kept on disk. `upto` stops the choice period from ever fitting on later data."""
    end = upto or END[k]
    p = f"{DATA}/s1_{k}_{'_'.join(extra) or 'none'}_{end}.pkl"
    if not os.path.exists(p):
        pickle.dump(M.stage1(H, START[k], end, extra), open(p, "wb"))
    return pickle.load(open(p, "rb"))


def build(H, D, c, k="new", end=B):
    """All positions under the settings c."""
    a, lev1 = START[k], D["aux"].lev.reindex(H.index)
    qa, gain = M.curve(D, H)
    X, lev = M.inputs2(H, c["s2"], gain if c["gain"] else None)
    ds = c["adapt"]
    first = "2022-04-01" if k == "new" else a                    # forecasts before the scored period, so that the adaptive layer has a history
    E = [M.ridge(H, X, lev, first, end, d) for d in ((365, 730, 1500) if c["memory"] == "mix" else (c["memory"],))]
    e2 = M.mix(H, E, lev) if len(E) > 1 else E[0]
    g1 = g2 = None
    if ds:
        g1 = M.slope(H, gain, H.sip - H.da, lev1, ds)
        g2 = M.slope(H, e2, H.sip - H.mid, lev, ds)
        qa, e2 = M.curve(D, H, g1)[0], e2 * g2
    size = M.size2(H, lev)
    q2 = M.join(qa, e2, c["full"], size)
    return dict(qa=qa, q2=q2, e2=e2, gain=gain, X=X, lev=lev, size=size, g1=g1, g2=g2)


def log(name, period, r):
    p, new = f"{RES}/trials.csv", not os.path.exists(f"{RES}/trials.csv")
    with open(p, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run", "period", "net", "per_mwh", "t", "sharpe", "drawdown", "double_cost", "half1", "half2"])
        w.writerow([name, period] + [r[k] for k in ("net", "per_mwh", "t", "sharpe", "drawdown", "double_cost", "half1", "half2")])


def run(H, D, c, name, a=A, b=B, k="new", say=True):
    P = build(H, D, c, k, b)
    o = M.profit(H, P["qa"], P["q2"], MW)
    r = M.score(o, a, b)
    if say:
        log(name, f"{a} to {b}", r)
        print(f"{name:44} net {r['net']:>8} /MWh {r['per_mwh']:>5} t {r['t']:>5} S {r['sharpe']:>5} DD {r['drawdown']:>7} x2 {r['double_cost']:>7} halves {r['half1']:>7} {r['half2']:>7}", flush=True)
    return o, r


def better(new, old):
    """Rule for keeping an addition: more profit in both halves, and t of the daily gain above 1."""
    d = (M.daily(new, A, B).net - M.daily(old, A, B).net)
    t = M.desk.nw_t(d)
    ok = bool(d[:HALF].sum() > 0 and d[HALF:].sum() > 0 and t > 1)
    print(f"    gain {d[:HALF].sum():.0f} and {d[HALF:].sum():.0f}, t {t:.2f}: {'kept' if ok else 'not kept'}", flush=True)
    return ok, round(float(t), 2)


def choose():
    H = table()
    H = H[H.dd <= B]
    c = dict(s1=(), s2=(), gain=False, full=5, memory=730, adapt=0)
    D0 = auction_forecast(H, (), upto=B)
    qa = M.curve(D0, H)[0]
    alone = M.profit(H, qa, qa, MW)
    r = M.score(alone, A, B)
    log("stage 1 alone", f"{A} to {B}", r)
    print("stage 1 alone", r)
    notes = {}
    # 1. stage 1 inputs, judged on stage 1 alone
    best1, D = alone, D0
    for n in ("weather", "stack"):
        e = c["s1"] + KINDS[n]
        Dn = auction_forecast(H, e, upto=B)
        q = M.curve(Dn, H)[0]
        o = M.profit(H, q, q, MW)
        r = M.score(o, A, B); log(f"stage 1 + {n}", f"{A} to {B}", r); print(f"stage 1 + {n}", r)
        ok, notes[f"stage 1 {n}"] = better(o, best1)
        if ok:
            c["s1"], best1, D = e, o, Dn
    # 2. stage 2 inputs
    best, _ = run(H, D, c, "two stages")
    ok, notes["two stages over one"] = better(best, best1)
    for n, ch in (("weather", dict(s2=tuple(M.WX["B"]))), ("outages", dict(s2=("outB", "outA"))), ("gain from stage 1", dict(gain=True))):
        new = {**c, **ch}
        if "s2" in ch:
            new["s2"] = c["s2"] + ch["s2"]
        o, _ = run(H, D, new, f"stage 2 + {n}")
        ok, notes[f"stage 2 {n}"] = better(o, best)
        if ok:
            c, best = new, o
    # 3 to 5
    for key, opts in (("full", (10, 20)), ("memory", (365, 1500, "mix")), ("adapt", (180, 365))):
        for v in opts:
            new = {**c, key: v}
            o, _ = run(H, D, new, f"{key} = {v}")
            ok, notes[f"{key} {v}"] = better(o, best)
            if ok:
                c, best = new, o
    json.dump({"settings": c, "t_of_gain": notes}, open(f"{RES}/choices.json", "w"), indent=1)
    print(c)


if __name__ == "__main__":
    {"choose": choose}[sys.argv[1]]() if sys.argv[1] == "choose" else __import__("final").main(sys.argv[1])
