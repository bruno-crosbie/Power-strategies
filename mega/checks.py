"""Attempts to break the result, run after the scores. None of them changes the strategy. Writes results/checks.json."""
import json
import numpy as np, pandas as pd
import auction as S, final as F, model as M, study as T
from fetch import DATA

PER = {"choice 2022-24": ("new", T.A, T.B), "test 2025-26": ("new", "2025-01-01", T.END["new"]), "older 2017-20": ("old", T.START["old"], T.END["old"])}


def early(H, k, hours):
    """The revision decided `hours` earlier: outcomes and forecasts that much older."""
    J, d = H.copy(), f"{DATA}/{k}"
    cut = H.index - pd.Timedelta(minutes=510 + 60 * hours)
    J["windB"] = S._asof(S._load(d, "wind", None), H.index, cut)
    if k == "new":
        ndf, sol, imb = (S._load(d, n, None) for n in ("ndf", "solar", "imb"))
        J["ndfB"], J["solB"], J["imbB"] = S._hourly(ndf, H.index, cut), S._hourly(sol, H.index, cut, "s"), S._hourly(imb, H.index, cut)
        J["imbB4"] = pd.concat([pd.Series(S._hourly(imb, H.index + pd.Timedelta(hours=j), cut), H.index) for j in (-2, -1, 1, 2)], axis=1).mean(axis=1)
    return J


def features_shifted(J, hours):
    """features_b with outcomes lagged by `hours` more."""
    Z = J.copy()
    for c in ("niv", "sip", "mid", "da", "windo", "nimp"):
        Z[c] = J[c].shift(hours)
    X, _ = S.features_b(Z)
    X0, lev = S.features_b(J)
    for c in ("dalev", "ms14"):
        X[c] = X0[c]
    if hours:
        X["werr"] = (J.windo - J.windB).shift(11 + hours) / 1e3
        X["werr4"] = X.werr.rolling(4, min_periods=1).mean()
    return X, lev


def main():
    out = {}
    c = json.load(open(f"{T.RES}/choices.json"))["settings"]
    P, H = {}, {}
    for k in ("new", "old"):
        H[k] = T.table(k); H[k] = H[k][H[k].dd <= T.END[k]]
        P[k] = T.build(H[k], T.auction_forecast(H[k], tuple(c["s1"]), k), c, k, T.END[k])
    sc = lambda k, o, a, b: {x: M.score(o, a, b)[x] for x in ("net", "per_mwh", "t", "sharpe", "drawdown")}
    for n, (k, a, b) in PER.items():
        h, p = H[k], P[k]
        zero = p["qa"] * 0
        r = {"combined": sc(k, M.profit(h, p["qa"], p["q2"]), a, b)}
        # a rule that lets a trader hold nothing into settlement: everything bought or sold in the auction is closed at the index
        size, gain = p["size"], p["gain"]
        r["always flat at settlement"] = sc(k, M.profit(h, p["qa"], zero), a, b)
        # stage 2 may only close or cut, never add or reverse
        cut = pd.Series(np.where(np.sign(p["q2"]) == np.sign(p["qa"]), np.sign(p["qa"]) * np.minimum(p["q2"].abs(), p["qa"].abs()), 0), h.index)
        r["revision may only reduce"] = sc(k, M.profit(h, p["qa"], cut), a, b)
        for e in (2, 4, 8):
            J = early(h, k, e)
            X, lev = features_shifted(J, e)
            E = [M.ridge(J, X, lev, "2022-04-01" if k == "new" else T.START["old"], T.END[k], d) for d in (365, 730, 1500)]
            q = M.join(p["qa"], M.mix(J, E, lev), c["full"], size)
            r[f"revision {e} h earlier"] = sc(k, M.profit(h, p["qa"], q), a, b)
        r["revision from another week"] = sc(k, M.profit(h, p["qa"], M.join(p["qa"], p["e2"].shift(168), c["full"], size)), a, b)
        for x in (1, 2, 3):
            w = h.copy(); w["mid"] = h.mid + x * np.sign(p["q2"] - p["qa"])
            r[f"index fill GBP {x} worse"] = sc(k, M.profit(w, p["qa"], p["q2"]), a, b)
        o = M.profit(h, p["qa"], p["q2"])
        d = M.daily(o, a, b).net.to_numpy()
        rng = np.random.default_rng(1)
        s = np.concatenate([np.arange(5)[None, None, :] + rng.integers(0, len(d) - 5, (4000, len(d) // 5))[..., None]], axis=0).reshape(4000, -1)
        yr = d[s].mean(1) * 365.25
        r["bootstrap"] = {"low5": round(float(np.quantile(yr, .05))), "mid": round(float(np.median(yr))), "high95": round(float(np.quantile(yr, .95))), "loss_chance": round(float((yr < 0).mean()), 4)}
        dq = p["q2"] - p["qa"]
        kind = np.select([dq == 0, (np.sign(p["q2"]) == -np.sign(p["qa"])) & (p["qa"] != 0), p["qa"] == 0, p["q2"].abs() < p["qa"].abs()], ["none", "reverse", "open new", "cut"], "add")
        g = pd.DataFrame({"k": kind, "v": (dq * (h.sipf - h.mid)).fillna(0) * 10 - dq.abs() * 10, "m": dq.abs() * 10})[(h.dd >= a) & (h.dd <= b)].groupby("k").sum()
        r["revision by kind"] = {i: {"net": round(x.v), "mwh": round(x.m), "per_mwh": round(x.v / max(x.m, 1), 2)} for i, x in g.iterrows() if i != "none"}
        out[n] = r
        print(n)
        for i, x in r.items():
            print("  ", f"{i:32}", x)
    json.dump(out, open(f"{T.RES}/checks.json", "w"), indent=1)


if __name__ == "__main__":
    main()
