"""Sizing only: the reference forecasts are kept, the volume follows expected gain over predicted one-sided variance, with hours of a day correlated."""
import numpy as np, pandas as pd
import auction as S, model as M
import harness as h

TABLES = ("new", "old")
C = dict(ka=5.0, kb=5.0, s0=40.0, pa=1.0, pb=1.0, lo=2.0, rho=0.25, day=4.0, nb=0.35, side=True, risk=True, tight=True)
G = S.GRID


def _roll(H, s, k, n):
    return S._lag(H, s, k, lambda W: W.rolling(n, min_periods=max(4, n // 3)).mean())


def spread(H, stage, start, end):
    """Predicted size of sip - da (A) or sip - mid (B), then its lower and upper semi-deviation in GBP/MWh. Refitted monthly, labels to D-3."""
    if stage == "A":
        F, aux = S.features_a(H); lev = aux.lev; z = ((H.sip - H.da) / lev).clip(-2, 2)
        X = F[[c for c in F if c[0] == "h" and c[1:].isdigit()] + ["res", "res_x", "res7", "sin", "cos", "loglev", "we", "wind", "sol", "p1"]].copy()
        for c in ("odm", "ods"):
            X[c] = F[c].abs()
    else:
        F, lev = S.features_b(H); z = ((H.sip - H.mid) / lev).clip(-2, 2)
        X = F[[c for c in F if c[0] == "e" and c[1:].isdigit()] + ["dalev", "wind", "sol", "ndf", "imb", "we"]].copy()
        X["loglev"] = np.log(lev / 80)
        for c in ("ms4", "niv4", "werr", "wrev"):
            X[c] = F[c].abs()
        X["v24"] = np.log(z.abs().shift(11).rolling(24, min_periods=12).mean() + .05)
    a = z.abs()
    for n in (7, 28):
        X[f"v{n}d"] = np.log(_roll(H, a, 2, n) + .05)
    X["vall"] = np.log(H.dd.map(a.groupby(H.dd).mean().rolling(14, min_periods=7).mean().shift(2)) + .05)
    X["vlong"] = np.log(H.dd.map(a.groupby(H.dd).mean().rolling(90, min_periods=30).mean().shift(2)) + .05)
    ok, y = X.notna().all(axis=1) & lev.notna(), np.log(a + .05)
    bl = ((H.hr + 1) % 24) // 4
    lo, up = pd.Series(np.nan, H.index), pd.Series(np.nan, H.index)
    for m in M.months(start, end):
        tr = ok & y.notna() & (H.dd < m - pd.Timedelta(days=2)) & (H.dd >= m - pd.Timedelta(days=1100))
        te = ok & (H.dd >= m) & (H.dd < m + pd.offsets.MonthBegin(1)) & (H.dd <= pd.Timestamp(end))
        if not te.any() or tr.sum() < 24 * 100:
            continue
        r = S._Ridge().fit(X[tr], y[tr].to_numpy())
        cl = lambda Z: Z.clip(X[tr].quantile(.005), X[tr].quantile(.995), axis=1)
        st, sp = np.exp(r.predict(cl(X[tr]))), np.exp(r.predict(cl(X[te])))
        u = (z[tr] / st).clip(-6, 6)
        for s, v in ((lo, u.clip(upper=0) ** 2), (up, u.clip(lower=0) ** 2)):
            g = v.groupby(bl[tr]).mean(); g = (g + v.mean()) / 2                    # half way to the all-hours value
            s[te] = np.sqrt(2 * bl[te].map(g)) * sp
    return lo * lev, up * lev


def _k(s, base, pw, c):
    return base * (s / c["s0"]).clip(.25, 4) ** pw


def auction(H, k, start, end, B, src, c=C):
    D = B["D"]; ix, at, P = D["ix"], D["aux"], D["P"]
    lo, up = (s.reindex(ix) for s in spread(H, "A", start, end))
    if not c["side"]:
        lo = up = np.sqrt((lo ** 2 + up ** 2) / 2)
    kb, ks = (_k(s, c["ka"], c["pa"], c).fillna(1e9).to_numpy()[:, None] for s in (lo, up))
    r = M.risk(H).reindex(ix).fillna(0).to_numpy()[:, None] if c["risk"] else 1.0
    qb, qs = np.clip((P - c["lo"]) / kb, 0, 1) * r, np.clip((-P - c["lo"]) / ks, 0, 1) * r
    if c["tight"]:
        qs[at.tight.to_numpy(bool)] = 0
    O = h.orders(ix, at, qb, qs)
    if c["day"]:                                                                   # day risk at yesterday's price, shrunk above the budget
        g = np.clip(np.searchsorted(G, ((at.p1 - at.p7) / at.lev).fillna(0).to_numpy()), 0, len(G) - 1)
        n = np.arange(len(g)); q = O["qb"][n, g] - O["qs"][n, g]
        x = pd.Series(q * np.where(q > 0, lo, up), ix); d = H.dd.reindex(ix)
        v = np.sqrt((1 - c["rho"]) * (x ** 2).groupby(d).sum() + c["rho"] * x.groupby(d).sum() ** 2)
        f = d.map((c["day"] * c["s0"] / v.clip(lower=1e-6)).clip(upper=1)).to_numpy()[:, None]
        O["qb"], O["qs"] = O["qb"] * f, O["qs"] * f
    return O


def revise(H, k, qa, start, end, B, src, c=C):
    e, size = B["e2"], B["size"]
    lo, up = spread(H, "B", start, end)
    if not c["side"]:
        lo = up = np.sqrt((lo ** 2 + up ** 2) / 2)
    kb, ks = _k(lo, c["kb"], c["pb"], c), _k(up, c["kb"], c["pb"], c)
    if not c["nb"]:
        f = lambda x: np.where(x > 0, x / kb, x / ks)
        u, d = f(e - M.C_MID), f(e + M.C_MID)
        new = np.clip(np.where(qa < u, u, np.where(qa > d, d, qa)), -size, size)
        return pd.Series(np.where(e.notna() & kb.notna() & ks.notna(), new, qa), H.index).round(2)
    # one hour after another: positions already fixed (earlier hours) or held from the auction (later hours of the day) add to the risk of this one
    q, E, L, U, z, day = (np.asarray(x, float).copy() for x in (qa, e, kb, ks, size, H.dd.astype("int64")))
    w = c["nb"] ** np.arange(1, 4)
    for i in range(3, len(q) - 3):
        if not (np.isfinite(E[i]) and np.isfinite(L[i]) and np.isfinite(U[i])):
            continue
        near = sum(w[j - 1] * (q[i - j] + q[i + j] * (day[i + j] == day[i])) for j in (1, 2, 3))
        g = E[i] - near * (L[i] + U[i]) / 2
        u, d = g - M.C_MID, g + M.C_MID
        u, d = u / (L[i] if u > 0 else U[i]), d / (L[i] if d > 0 else U[i])
        q[i] = np.round(min(max(u if q[i] < u else d if q[i] > d else q[i], -z[i]), z[i]), 2)
    return pd.Series(q, H.index)
