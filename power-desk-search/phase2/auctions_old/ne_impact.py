"""own price impact from the published bids (files to December 2024), New England.
Competing demand for one of our orders = every cleared BUY bid between nodes that priced the same as our source and nodes that priced the same as our sink
(within tol), i.e. bids for the same capacity. Our MW push out the cheapest of them first; we pay the price of the last one pushed out."""
import glob, sys, ne_fast as Q, numpy as np, pandas as pd
N, S, desk = Q.N, Q.S, Q.desk; F = Q.load(); A, B = "2019-10", "2024-12"
BF = "/home/user/desk/newengland/ftr/hb_{}.csv"


def bids(m):
    x = pd.read_csv(BF.format(str(m).replace("-", "")), skiprows=6, header=None, dtype=str, usecols=[0, 2, 5, 8, 9, 10, 11, 13, 14], names=["t", "m", "src", "a", "b", "snk", "c", "d", "bs", "cls", "mw", "px", "st", "who", "auc"]); x = x[x.t == "D"]
    u = x.auc.str.split(expand=True); x["am"] = pd.PeriodIndex(u[1] + "-" + u[0].map(S.MON).astype(str).str.zfill(2), freq="M"); x["pm"] = m
    for c in ("mw", "px"): x[c] = x[c].astype(float)
    for c in ("src", "snk"): x[c] = F.ix.reindex(x[c].astype(int)).values
    return x[(x.bs == "BUY") & x.src.notna() & x.snk.notna()].astype({"src": int, "snk": int})[["am", "pm", "cls", "src", "snk", "mw", "px", "who"]]


def curves(orders):
    """per order: arrays of competing cleared bids (bid price above clearing, MW), ascending price; key of the capacity group"""
    out = {}
    for m, om in orders.groupby("month"):
        b = bids(m)
        for (a, c), o in om.groupby(["auction", "cls"]):
            k = b[(b.am == a) & (b.cls == c)]; v = F.pr.get((a, m, c))
            if v is None or not len(k): continue
            cp = v[k.snk.values] - v[k.src.values]; k = k[k.px.values > cp + 1e-6]; s, t, p, w = v[k.src.values], v[k.snk.values], k.px.values - (v[k.snk.values] - v[k.src.values]), k.mw.values
            for name, tol in (("tight", lambda z: .02), ("loose", lambda z: max(1., .05 * abs(z)))):
                for i in o.itertuples():
                    ps, pt = v[i.src], v[i.snk]; e = tol(pt - ps); z = (np.abs(s - ps) <= e) & (np.abs(t - pt) <= e); q = np.argsort(p[z]); out.setdefault(name, {})[i.Index] = (np.round(ps, 1), np.round(pt, 1), p[z][q], np.cumsum(w[z][q]))
    return out


def run(x, C, scale, gap=1.0):
    """re-settle at `scale` times the frozen size; orders on the same capacity move the price together. Orders with no competing bid pay the frozen slip times scale."""
    y = x.copy(); y["mw"] = x.mw * scale; paid = np.full(len(y), np.nan); fill = np.zeros(len(y), bool); none = np.zeros(len(y), bool)
    key = [(a, m, c) + (C[i][:2] if i in C else (None, None)) for i, a, m, c in zip(y.index, y.auction, y.month, y.cls)]
    pos = {i: k for k, i in enumerate(y.index)}
    for _, g in y.groupby(pd.Series(key, y.index), sort=False).groups.items() if False else pd.Series(y.index, pd.MultiIndex.from_tuples(key)).groupby(level=[0, 1, 2, 3, 4], dropna=False, sort=False):
        g = [i for i in g.values if np.isfinite(y.price[i]) and y.price[i] <= y.limit[i]]
        if not g: continue
        g.sort(key=lambda i: y.price[i] - y.limit[i]); cum = 0.; add = 0.; ok = []
        p, w = C[g[0]][2:] if g[0] in C else (np.zeros(0), np.zeros(0))
        for i in g:
            q = cum + y.mw[i]
            if not len(p): d = 0.
            else:
                j = np.searchsorted(w, q); d = p[j] if j < len(p) else np.inf
            if y.price[i] + d > y.limit[i]: continue
            cum, add = q, d; ok.append(i)
        for i in ok:
            k = pos[i]; fill[k] = True; none[k] = not len(p); base = max(y.price[i], y.ref[i] - 2 * abs(y.ref[i]) - 25)
            slip = add if len(p) else gap * scale * (1 + .1 * abs(base)); paid[k] = base + max(slip, 0.)
    y["fill"], y["paid"], y["none"] = fill, paid, none; pay = np.nan_to_num(y.pay.values); y["gross"] = np.where(fill, y.mw * (pay - np.nan_to_num(paid)), 0.); y["cost"] = S.FEE_BID + fill * S.FEE_CLEAR; y["mwh"] = np.where(fill, x.mw * scale * [S._hours(m, c) for m, c in zip(y.month, y.cls)], 0.); y["net"] = y.gross - y.cost
    return y


if __name__ == "__main__":
    x = F.settle(F.orders(A, B)); x = x[x.auction >= pd.Period("2019-10")].reset_index(drop=True); C = curves(x); rows = []
    import pickle; pickle.dump(C, open(f"{N.W}/curves.pkl", "wb"), protocol=5)
    for i, n in (("frozen assumption", None),): pass
    sc = lambda z: F.score(z, "2020-01", B)
    for rs in (("shadow", "history", "forward"), ("forward",), ("shadow", "history")):
        lab = {3: "book", 1: "forward", 2: "prompt"}[len(rs)]; k = x[x.rule.isin(rs)]; r = sc(k)[0]
        rows.append(dict(part=lab, method="frozen: $1 + 10%", scale=1, net=r["net"], t=r["t"], net_per_mwh=r["net_per_mwh"], fills=int(k.fill.sum()), avg_mw=k[k.fill].mw.sum() / 60, no_competitor=np.nan))
        for m in ("tight", "loose"):
            for f in (.1, .25, .5, 1, 2, 3, 5, 10):
                y = run(k, C[m], f); r = sc(y)[0]; rows.append(dict(part=lab, method=m, scale=f, net=r["net"], t=r["t"], net_per_mwh=r["net_per_mwh"], fills=int(y.fill.sum()), avg_mw=y[y.fill].mw.sum() / 60, no_competitor=y[y.fill].none.mean())); print({a: (round(float(b), 3) if not isinstance(b, str) else b) for a, b in rows[-1].items()}, flush=True)
    pd.DataFrame(rows).round(4).to_csv("results/ne_size_impact.csv", index=False)
