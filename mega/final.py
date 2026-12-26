"""Scores with the settings of results/choices.json. Called by study.py: score (2025 to 2026) and older (October 2017 to September 2020)."""
import json, sys
import numpy as np, pandas as pd
import model as M, study as T

OLD_BOOK = f"{M.HERE}/../portfolio/results"


def positions(H, D, c, k):
    P = T.build(H, D, c, k, T.END[k])
    X3 = M.inputs3(H, P["X"], P["lev"])
    e3 = M.ridge(H, X3, P["lev"], T.START[k] if k == "old" else "2022-04-01", T.END[k], 730)
    if c["adapt"]:
        e3 = e3 * M.slope(H, e3, H.sip - H.mid, P["lev"], c["adapt"])
    base = P["e2"].fillna(0)
    P["fill3"] = H.mid + M.PASS * (e3 - base)                       # the screen price has already followed most of the news
    P["e3"] = e3
    P["q3"] = M.join(P["q2"], e3 - M.PASS * (e3 - base), c["full"], P["size"])
    return P


def lines(H, P, a, b, mw=10):
    qa, q2 = P["qa"], P["q2"]
    zero = qa * 0
    alone2 = M.join(zero, P["e2"], P["full"], P["size"])
    O = {"auction": M.profit(H, qa, qa, mw), "within": M.profit(H, zero, alone2, mw), "both": M.profit(H, qa, q2, mw),
         "late": M.profit(H, qa, q2, mw, P["q3"], P["fill3"])}
    return O, {k: M.score(o, a, b) for k, o in O.items()}


def gain(x, y, a, b):
    d = M.daily(x, a, b).net - M.daily(y, a, b).net
    return dict(gain=round(d.sum()), t=round(float(M.desk.nw_t(d)), 2))


def book(a, b):
    """The five models of the present paper book at their live weights."""
    h = pd.read_csv(f"{OLD_BOOK}/daily_history.csv", parse_dates=["day"]).pivot_table(index="day", columns="model", values="pnl_gbp", aggfunc="sum")
    w = dict(imbalance=3, remit_E=0, remit_I=1, ridge_spread3=3, ridge_limit3=.5)
    return sum(h[k].fillna(0) * v for k, v in w.items()).reindex(pd.date_range(a, b), fill_value=0.0)


def sharpe(x):
    return round(float(x.mean() / x.std() * 365 ** .5), 2)


def main(what):
    k = {"score": "new", "older": "old"}[what]
    c = json.load(open(f"{T.RES}/choices.json"))["settings"]
    if k == "old":
        c = {**c, "s1": (), "s2": ()}                                # those inputs do not exist before 2021
    H, D = T.table(k), None
    H = H[H.dd <= T.END[k]]
    D = T.auction_forecast(H, tuple(c["s1"]), k)
    P = positions(H, D, c, k)
    P["full"] = c["full"]
    a, b = ("2025-01-01", T.END["new"]) if k == "new" else (T.START["old"], T.END["old"])
    O, R = lines(H, P, a, b)
    out = {"period": [a, b], "lines": R, "two_over_one": gain(O["both"], O["auction"], a, b), "late_over_two": gain(O["late"], O["both"], a, b)}
    if k == "new":
        out["choice_period"] = {n: M.score(o, T.A, T.B) for n, o in O.items()}
        out["choice_gain"] = gain(O["both"], O["auction"], T.A, T.B)
        x, y = book("2025-07-01", "2026-11-30"), M.daily(O["both"], "2025-07-01", "2026-11-30").net
        out["book"] = {"present": sharpe(x), "combined": sharpe(y), "present_net": round(x.sum()), "combined_net": round(y.sum()), "corr": round(float(x.corr(y)), 2),
                       "auction_only": sharpe(M.daily(O["auction"], "2025-07-01", "2026-11-30").net)}
    out["size"] = [dict(mw=m, period=n, **M.score(M.profit(H, P["qa"], P["q2"], m), *p)) for m in (1, 5, 10, 15, 20, 30, 40, 50)
                   for n, p in ((("choice", (T.A, T.B)), ("test", (a, b))) if k == "new" else (("older", (a, b)),))]
    out["triple_cost"] = M.score(M.profit(H, P["qa"], P["q2"], 10, cost=3.0), a, b)["net"]
    json.dump(out, open(f"{T.RES}/{what}.json", "w"), indent=1)
    first = T.A if k == "new" else a
    d = pd.concat({n: M.daily(o, first, b)[["auction", "revision", "late", "impact", "cost", "mwh", "net"]] for n, o in O.items()}, axis=1).round(2)
    d.columns = [f"{x}_{y}" for x, y in d.columns]
    d.to_csv(f"{T.RES}/daily_{what}.csv", index_label="day")
    keep = pd.DataFrame({"dd": H.dd, "da": H.da, "mid": H.mid, "sip": H.sipf, "niv": H.niv, "gain": P["gain"], "e2": P["e2"], "e3": P["e3"], "qa": P["qa"], "q2": P["q2"], "q3": P["q3"],
                         "g1": P["g1"] if P["g1"] is not None else 1.0, "g2": P["g2"] if P["g2"] is not None else 1.0, "net": O["both"].net})
    keep[keep.dd >= first].to_parquet(f"{T.DATA}/hours_{what}.parquet")
    print(json.dumps({x: out[x] for x in out if x != "size"}, indent=1))
    print(pd.DataFrame(out["size"])[["mw", "period", "per_year", "per_mwh", "t", "sharpe", "drawdown", "worst"]].to_string())
