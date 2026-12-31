"""fast copy of the frozen New England rules with every setting open, for the depth tests. Checked against the frozen code in ne_fast_check()."""
import os, pickle, ne_old as N, numpy as np, pandas as pd
S, desk = N.S, N.desk
DEF = dict(RISK=300., CAP=10., SDMIN=20., TOP=4, MIN_MONTHS=9, MIN_T=1.5, MIN_BIDS=15, FWD=.5, CORR=.7, HIST=12, HLIM=.75, HMIN=10., HNEG=.25, HLOOK=6, SREL=.5, SABS=5.,
           SLIP_ABS=1., SLIP_REL=.1, FLOOR=2., LAG=0, cluster=True, spec=True, rules=("shadow", "history", "forward"), counterflow=True, size_mult=1., use_limit=True, fwd_max=99)


class Fast:
    def __init__(s, D):
        s.D = D; ids = np.array(sorted(set(D.month.columns) | set(D.price.columns) | set(D.awards.src) | set(D.awards.snk))); s.ids = ids; s.ix = pd.Series(np.arange(len(ids)), ids); n = len(ids)
        s.mon = {k: r for k, r in zip(D.month.index, D.month.reindex(columns=ids).values)}; s.pr = {k: r for k, r in zip(D.price.index, D.price.reindex(columns=ids).values)}
        s.day = {c: (d.index.values, np.nan_to_num(d.reindex(columns=ids).values).astype("f4")) for c, d in D.daily.items()}; s.full = D.full
        a = D.awards; s.aw = pd.DataFrame(dict(am=a.am.values, pm=a.pm.values, cid=a.cid.values, buy=(a.bs == "BUY").values, cls=a.cls.values, src=s.ix[a.src].values, snk=s.ix[a.snk].values, mw=a.mw.values, px=a.px.values))
        s.pro = {m: g for m, g in s.aw[s.aw.am == s.aw.pm].groupby("am")}; s.nan = np.full(n, np.nan)
        P, B = {}, {}
        for m, g in s.pro.items():
            B[m] = g[g.buy].groupby("cid").size()
            if m not in D.full: continue
            pay = np.full(len(g), np.nan)
            for c in S.CLS:
                k = (g.cls == c).values; v = s.mon[m, c]; pay[k] = v[g.snk.values[k]] - v[g.src.values[k]]
            P[m] = pd.Series(np.where(g.buy, 1, -1) * g.mw.values * (pay - g.px.values), g.cid.values).groupby(level=0).sum()
        s.pnl = pd.DataFrame(P).T.sort_index(); s.nbuy = pd.DataFrame(B).T.sort_index(); s.pnl.index = pd.PeriodIndex(s.pnl.index, freq="M"); s.nbuy.index = pd.PeriodIndex(s.nbuy.index, freq="M"); s._t = {}

    def path(s, tab, k, a, b): v = tab.get(k, s.nan); return v[b] - v[a]

    def specialists(s, M, p, lag=0):
        k = (M, p["TOP"], p["MIN_MONTHS"], p["MIN_T"], p["MIN_BIDS"], lag)
        if k not in s._t:
            h, n = s.pnl[s.pnl.index <= M - 2 - lag], s.nbuy[s.nbuy.index <= M - 1 - lag]; t = {}
            for c in h:
                x = h[c].dropna()
                if len(x) >= p["MIN_MONTHS"] and c in n and n[c].median() >= p["MIN_BIDS"] and h[c].iloc[-6:].notna().any(): t[c] = desk.nw_t(x, 1)
            s._t[k] = [c for c, v in sorted(t.items(), key=lambda z: (-z[1], z[0]))[:p["TOP"]] if v > p["MIN_T"]]
        return s._t[k]

    def hist(s, M, c, a, b, p):
        H = np.array([s.path(s.mon, (M - k, c), a, b) for k in range(2, 2 + p["HIST"])])
        with np.errstate(all="ignore"):
            import warnings; warnings.simplefilter("ignore")
            return np.nanmean(H, 0), np.maximum(np.nan_to_num(np.nanstd(H, 0)), p["SDMIN"]), (H < -1).mean(0)

    def keep(s, M, c, a, b, score, p):
        o = np.lexsort((s.ids[b], s.ids[a], -score))
        if not p["cluster"] or not len(a): return o
        a, b = a[o], b[o]; cut = np.datetime64((M - 1).to_timestamp() + pd.Timedelta(days=4)); d, V = s.day[c]
        if len(d) and d[0] <= cut - np.timedelta64(364, "D"):
            W = V[(d >= cut - np.timedelta64(364, "D")) & (d <= cut)]; Z = W[:, b] - W[:, a]; Z = np.sign(Z) * np.log1p(np.abs(Z) / 5); lim = p["CORR"]
        else:
            W = np.nan_to_num(np.array([s.mon[M - i, c] for i in range(2, 2 + N.CL_MONTHS) if (M - i, c) in s.mon])); Z = W[:, b] - W[:, a]; Z = np.sign(Z) * np.log1p(np.abs(Z) / N.CL_SCALE); lim = p["CORR"] + N.CL_CORR - .7
        nrm = np.sqrt((Z ** 2).sum(0)); Z = Z / np.where(nrm > 1e-3, nrm, 1); G = Z.T @ Z; dead = np.zeros(len(a), bool); k = []
        for i in range(len(a)):
            if not dead[i]: k.append(i); dead |= G[i] > lim
        return o[k]

    def cand(s, M, c, months, spec=None):
        L = [g[g.buy & (g.cls == c) & (True if spec is None else g.cid.isin(spec))][["src", "snk"]] for m, g in s.pro.items() if m in months]
        if not L: return np.zeros(0, int), np.zeros(0, int)
        g = pd.concat(L).drop_duplicates(); return g.src.values, g.snk.values

    def orders(s, start, end, **kw):
        p = {**DEF, **kw}; first, last = pd.Period(start, "M"), pd.Period(end, "M"); out, held = [], {}; L = p["LAG"]
        def add(rule, M, pm, c, a, b, mw, limit, ref, m12, sd): out.append(pd.DataFrame(dict(auction=M, month=pm, cls=c, src=a, snk=b, rule=rule, mw=mw, limit=limit, ref=ref, m12=m12, sd=sd)))
        def size(sd, ref): return np.minimum(p["RISK"] / np.maximum(sd, .5 * np.abs(ref)), p["CAP"]).round(1)
        for M in pd.period_range(max(first - 11, pd.Period("2014-03")), last, freq="M"):
            if M - 1 not in s.pro: continue
            for c in S.CLS:
                if M >= first and "shadow" in p["rules"]:
                    a, b = s.cand(M, c, {M - 1 - L}, s.specialists(M, p, L) if p["spec"] else None); ref = s.path(s.pr, (M - 1, M - 1, c), a, b); k = np.isfinite(ref); a, b, ref = a[k], b[k], ref[k]
                    if len(a):
                        m12, sd, neg = s.hist(M, c, a, b, p); sc = np.clip((m12 - ref) / (sd + 20), -3, 3); k = s.keep(M, c, a, b, np.where(np.isnan(sc), -3, sc), p)
                        add("shadow", M, M, c, a[k], b[k], size(sd, ref)[k], (ref + p["SREL"] * np.abs(ref) + p["SABS"])[k], ref[k], m12[k], sd[k])
                pms = ([M] if M >= first and "history" in p["rules"] else []) + ([q for q in pd.period_range(M + 1, f"{M.year}-12", freq="M") if M.month > 1 and first <= q <= last and (q - M).n <= p["fwd_max"]] if "forward" in p["rules"] else [])
                if not pms: continue
                a0, b0 = s.cand(M, c, {M - 1 - L - i for i in range(p["HLOOK"])}); m0, s0, n0 = s.hist(M, c, a0, b0, p); ok = (m0 > p["HMIN"]) & (n0 <= p["HNEG"])
                for pm in pms:
                    ref = s.path(s.pr, (M - 1, pm if pm > M else M - 1, c), a0, b0); k = ok & np.isfinite(ref)
                    if not k.any(): continue
                    a, b, ref, m12, sd = a0[k], b0[k], ref[k], m0[k], s0[k]; k = s.keep(M, c, a, b, np.clip((m12 - ref) / (sd + 20), -3, 3), p); a, b, ref, m12, sd = a[k], b[k], ref[k], m12[k], sd[k]
                    mw, lim = size(sd, ref), p["HLIM"] * m12
                    if pm > M:
                        key = list(zip([pm] * len(a), [c] * len(a), a, b)); mw = np.minimum((p["FWD"] * mw).round(1), np.array([p["FWD"] * p["CAP"] - held.get(i, 0.) for i in key])).round(1); px = s.path(s.pr, (M, pm, c), a, b)
                        for i, m, f in zip(key, mw, px <= lim):
                            if f and m >= .5: held[i] = held.get(i, 0.) + m
                        k = mw >= .5; a, b, mw, lim, ref, m12, sd = (z[k] for z in (a, b, mw, lim, ref, m12, sd))
                    add("history" if pm == M else "forward", M, pm, c, a, b, mw, lim, ref, m12, sd)
        x = pd.concat(out); x = x[x.mw >= .1].reset_index(drop=True); x["mw"] *= p["size_mult"]
        if not p["use_limit"]: x["limit"] = 1e9
        if not p["counterflow"]: x = x[x.ref >= 0].reset_index(drop=True)
        return x

    def settle(s, x, **kw):
        p = {**DEF, **kw}; x = x[x.month.isin(s.full)].copy(); price, pay, h = (np.full(len(x), np.nan) for _ in range(3)); x = x.reset_index(drop=True)
        for (a, m, c), i in x.groupby(["auction", "month", "cls"]).indices.items():
            price[i] = s.path(s.pr, (a, m, c), x.src.values[i], x.snk.values[i]); pay[i] = s.path(s.mon, (m, c), x.src.values[i], x.snk.values[i]); h[i] = S._hours(m, c)
        x["price"], x["pay"] = price, np.where(np.isfinite(price), pay, np.nan); x["fill"] = (price <= x.limit) & np.isfinite(price); ref = x.ref.values
        px = np.maximum(price, ref - p["FLOOR"] * np.abs(ref) - 25); px = px + p["SLIP_ABS"] + p["SLIP_REL"] * np.abs(px); f = x.month.map(lambda m: N.FUND.get(m.year, 1.)).values
        q = np.nan_to_num(x.pay.values); q = np.where(q > 0, q * f, q); x["paid"] = px; x["gross"] = np.where(x.fill, x.mw * (q - px), 0.); x["cost"] = S.FEE_BID + np.where(x.fill, S.FEE_CLEAR, 0.); x["mwh"] = np.where(x.fill, x.mw * h, 0.); x["net"] = x.gross - x.cost
        x["ahead"] = [(m - a).n for m, a in zip(x.month, x.auction)]
        return x

    def score(s, x, start, end):
        m = N.monthly(x, start, end); return desk.score(m, lags=1, best=1, freq="MS"), m


def load(end="2026-11-30"):
    f = f"{N.W}/fast.pkl"
    if os.path.exists(f): return pickle.load(open(f, "rb"))
    F = Fast(N.OldData(end)); F.names = F.D.names; F.all_awards = F.D.all_awards; del F.D; pickle.dump(F, open(f, "wb"), protocol=5); return F


if __name__ == "__main__":
    import time
    F = load(); t = time.time(); x = F.settle(F.orders("2014-03", "2020-09")); print("seconds", time.time() - t)
    for tag, f in (("older", x),):
        o = pd.read_parquet(f"{N.W}/ne_ftr_book_older.parquet"); y = f.assign(src=F.ids[f.src], snk=F.ids[f.snk], auction=f.auction.astype(str), month=f.month.astype(str)); k = ["auction", "month", "cls", "src", "snk", "rule"]
        z = o.merge(y, on=k, how="outer", suffixes=("", "_f"), indicator=True); print(tag, len(o), len(y), z._merge.value_counts().to_dict(), "net", o.net.sum(), y.net.sum(), "max diff", (z.net - z.net_f).abs().max())
