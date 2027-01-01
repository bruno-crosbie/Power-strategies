"""Analogue days: what happened on the most similar past hours, for the auction and for the revision, plus a small filter of the imbalance path.
Library: every past hour since 2016 (both tables), labels to delivery day m - 3, redrawn monthly. Settings chosen on Oct 2022 to Dec 2023; see NOTES.md."""
import numpy as np, pandas as pd
import auction as S, model as M
from scipy.signal import lfilter

TABLES = ("new", "old")
WA = dict(W=1, N=1, R=1, S=.5, I=3, P=3, C=.3)               # weight of each group of inputs in the distance, auction
WB = dict(I=1, M=1, P=1, W=1, N=1, X=1, C=1)                 # and revision
HALF, GAIN = 900, 1.5                                        # half-life of an analogue in days; kernel means are shrunk, so the revision forecast is scaled up
G = np.clip(S.GRID, -1, 1).astype("float32")
DAY = pd.Timedelta(days=1)


# ------------------------------------------------ scale-free inputs, one column per (group, name)
def _scale(H, s):
    """90% quantile of the daily mean over a year to D-2."""
    d = s.groupby(H.dd).mean()
    return H.dd.map(d.rolling(365, min_periods=60).quantile(.9).shift(2).bfill()).clip(lower=1e-3)


def _blocks(H, s, n):
    return s.groupby([H.dd, ((H.hr + 1) % 24) // n]).mean().unstack()


def _niv(H):
    """Imbalance over its mean absolute size in the year to D-2."""
    return 300 / H.dd.map(H.niv.abs().groupby(H.dd).mean().rolling(365, min_periods=30).mean().shift(2).bfill())


def _frame(X, H):
    return pd.DataFrame({k: np.asarray(v, float) for k, v in X.items()}, index=H.index)


def inputs_a(H):
    F, aux = S.features_a(H)
    X, nr = {}, _niv(H)
    for c, g in (("wind", "W"), ("ndf", "N")):
        r = H[c] / _scale(H, H[c]); B = _blocks(H, r, 4)
        for b in B: X[g, f"b{b}"] = H.dd.map(B[b])
        X[g, "loc"] = r
    r = H.ndf - H.wind; r = r / _scale(H, r)
    X["R", "loc"], X["R", "ramp"], X["R", "max"], X["R", "res7"] = r, r - r.shift(3), r.groupby(H.dd).transform("max"), F.res7
    X["S", "day"], X["S", "loc"] = F.sol_d, F.sol
    N = _blocks(H, H.niv * nr / 300, 8).shift(2)
    for b in N: X["I", f"n{b}"] = H.dd.map(N[b])
    X["I", "on"] = F.oniv * nr
    for c in ("ods", "odm", "d2ds", "d2dm"): X["I", c] = F[c]
    for c in ("p1", "p7", "dm2", "dm14", "ds14"): X["P", c] = F[c]
    for c in ("we", "sin", "cos"): X["C", c] = F[c]
    X = _frame(X, H)
    return X, aux, F.drop(columns=["p", "pk_p"]).notna().all(axis=1) & X.notna().all(axis=1) & aux[["lev", "p7"]].notna().all(axis=1)


def inputs_b(H):
    F, lev = S.features_b(H)
    X, nr, k = {}, _niv(H), 11
    n = H.niv * nr / 300
    for c in ("niv0", "niv1", "niv4", "niv24"): X["I", c] = F[c] * nr
    X["I", "n8"], X["I", "d1"], X["I", "d2"] = n.shift(k + 4).rolling(8).mean(), n.shift(13).rolling(3).mean(), n.shift(37).rolling(3).mean()
    for c in ("ms4", "ms24", "ms14", "md4"): X["M", c] = F[c]
    X["P", "lev"], X["P", "shape"] = F.dalev, (H.da / H.da.groupby(H.dd).transform("mean").clip(lower=10)).clip(-1, 3)
    X["W", "w"] = H.windB / _scale(H, H.windB)
    for c in ("wrev", "werr", "werr4"): X["W", c] = F[c]
    r = H.ndfB - H.windB
    X["N", "n"], X["N", "r"] = H.ndfB / _scale(H, H.ndfB), r / _scale(H, r)
    for c in ("sol", "srev", "nimp"): X["N", c] = F[c]
    for c in ("imb", "imb4"): X["X", c] = F[c]
    a = 2 * np.pi * H.dd.dt.dayofyear / 365
    X["C", "we"], X["C", "sin"], X["C", "cos"] = F.we, np.sin(a), np.cos(a)
    X = _frame(X, H)
    return X, lev, X.notna().all(axis=1) & lev.notna() & F.notna().all(axis=1)


# ------------------------------------------------ neighbours
def analogues(X, ok, known, hr, dd, first, start, end, W, K, hw):
    """For each hour: row numbers of its K nearest past hours of the same clock hour +- hw, and their weights."""
    n = pd.Series([c[0] for c in X.columns]).value_counts()
    w0 = np.array([np.sqrt(W[c[0]] / n[c[0]]) for c in X.columns])
    hv, A = hr.to_numpy(), X.to_numpy()
    for m in M.months(start, end):
        tr = (ok & known & (dd < m - 2 * DAY)).to_numpy()
        te = (ok & (dd >= m) & (dd < m + pd.offsets.MonthBegin(1)) & (dd <= pd.Timestamp(end))).to_numpy() & (X.index >= first)
        if not te.any() or tr.sum() < 24 * 150:
            continue
        mu, sd = A[tr].mean(0), A[tr].std(0); sd = np.where(sd > 1e-5, sd, 1e6)
        L, Q = ((((A[i] - mu) / sd).clip(-3, 3) * w0).astype("float32") for i in (tr, te))
        il, iq, age = np.flatnonzero(tr), np.flatnonzero(te), (m - dd[tr]).dt.days.to_numpy()
        for h in range(24):
            a, b = np.flatnonzero(hv[iq] == h), np.flatnonzero(np.abs((hv[il] - h + 12) % 24 - 12) <= hw)
            if not len(a):
                continue
            D = np.maximum((Q[a] ** 2).sum(1)[:, None] + (L[b] ** 2).sum(1)[None] - 2 * Q[a] @ L[b].T, 0)
            k = min(K, len(b) - 1)
            j = np.argpartition(D, k, axis=1)[:, :k]; d = np.take_along_axis(D, j, 1)
            w = np.exp(-2 * d / d.max(1, keepdims=True)) * .5 ** (age[b][j] / HALF)
            yield iq[a], il[b[j]], w / w.sum(1, keepdims=True)


def _both(H, k, src, f):
    """Inputs of this table, with the older table in front as extra library."""
    parts = [(H,) + f(H)]
    if k == "new":
        O = pd.read_parquet(f"{src}/mega/table_old.parquet")
        parts.insert(0, (O,) + f(O))
    return [pd.concat(x) for x in zip(*parts)]


def auction(H, k, start, end, B, src):
    """Expected gain at each possible auction price: mean outcome of the analogues, with a falling line in their own price.
    Second version: wider set of analogues, cut back where they disagree."""
    T, X, aux, ok = _both(H, k, src, inputs_a)
    lev = aux.lev; c1 = lambda s: (s / lev).clip(-1, 1)
    y = ((c1(T.sip - T.da) + c1((T.sip + T.mid) / 2 - T.da)) / 2).to_numpy()
    p = c1(T.da - aux.p7).to_numpy()
    known = pd.Series(np.isfinite(y) & np.isfinite(p), T.index)
    P, L = np.zeros((len(T), len(G)), "float32"), lev.to_numpy()[:, None]
    got = np.zeros(len(T), int)
    for K, hw, agree in ((400, 1, 0), (800, 3, .2)):
        for iq, j, w in analogues(X, ok, known, T.hr, T.dd, H.index[0], start, end, WA, K, hw):
            v, q = y[j], p[j]
            my, mp = (w * v).sum(1), (w * q).sum(1); q = q - mp[:, None]; ne = 1 / (w ** 2).sum(1)
            b = np.minimum(((w * q * v).sum(1) * ne - .5) / ((w * q * q).sum(1) * ne + 2), 0)          # slope pulled towards -0.25
            E = my[:, None] + b[:, None] * (G[None] - mp[:, None])
            if agree:
                sd = np.sqrt((w * (v - my[:, None] - b[:, None] * q) ** 2).sum(1))
                E = E * np.clip(np.abs(E) / sd[:, None] / agree, 0, 1)
            P[iq] += (E * L[iq] / 2).astype("float32"); got[iq] += 1
    i = np.flatnonzero(got == 2)
    return dict(ix=T.index[i], aux=aux.iloc[i], P=P[i])


# ------------------------------------------------ state of the imbalance
def path(H, s, lag=11):
    """Forecast 11 h ahead: slow mean of that hour (to D-3) plus a decaying state. Decay and gain are chosen monthly on two past years."""
    mu = pd.Series(S._lag(H, s, 3, lambda W: W.ewm(halflife=20, min_periods=10).mean()), H.index)
    v = (s - mu).fillna(0.0).clip(-5, 5).to_numpy()
    F = np.array([np.r_[np.zeros(lag), lfilter([g], [1, -a * (1 - g)], v)[:-lag]] * a ** lag for a in (.8, .9, .95, .98, .995) for g in (.05, .15, .4, .8)]).T
    o = np.zeros(len(s))
    for m in M.months(H.dd.iloc[0] + 60 * DAY, H.dd.max()):
        tr = ((H.dd < m - 2 * DAY) & (H.dd >= m - 730 * DAY)).to_numpy(); te = ((H.dd >= m) & (H.dd < m + pd.offsets.MonthBegin(1))).to_numpy()
        o[te] = F[te][:, np.argmin(((v[tr][:, None] - F[tr]) ** 2).mean(0))]
    return pd.Series(o, H.index), mu


def state_forecast(H):
    """(sip - mid) / level from the two filtered paths, the operator's imbalance and the wind revision: Bayesian regression updated daily, used 3 days later."""
    F, lev = S.features_b(H)
    y = ((H.sip - H.mid) / lev).clip(-1, 1)
    n, mn = path(H, H.niv / 300); s, ms = path(H, y)
    X = pd.concat([n, mn, s, ms, F.imb, F.imb4, F.wrev, pd.Series(1 / 3, H.index)], axis=1)
    ok = (X.notna().all(axis=1) & F.notna().all(axis=1) & lev.notna()).to_numpy()
    X, yv = X.fillna(0).to_numpy(), y.to_numpy(); use = ok & np.isfinite(yv)
    A, r, hist, e = 50 * np.eye(X.shape[1]), np.zeros(X.shape[1]), [], np.full(len(H), np.nan)
    at = pd.Series(np.arange(len(H))).groupby(H.dd.to_numpy()).indices
    for t, d in enumerate(sorted(at)):
        i = at[d]; u, z = i[ok[i]], i[use[i]]
        if t >= 63:
            e[u] = X[u] @ hist[t - 3]
        A = A + X[z].T @ X[z]; r = r + X[z].T @ yv[z]
        hist.append(np.linalg.solve(A, r))
    return pd.Series(e, H.index)


def revise(H, k, qa, start, end, B, src):
    T, X, lev, ok = _both(H, k, src, inputs_b)
    y = ((T.sip - T.mid) / lev).clip(-1, 1)
    yv, known, new = y.to_numpy(), y.notna(), pd.Series(T.index >= H.index[0], T.index)
    E = []
    for K, lib in ((400, known), (150, known & new)):          # all years; the recent table only
        e = np.full(len(T), np.nan)
        for iq, j, w in analogues(X, ok, lib, T.hr, T.dd, H.index[0], start, end, WB, K, 1):
            e[iq] = (w * yv[j]).sum(1)
        E.append(pd.Series(e, T.index).reindex(H.index))
    e = GAIN * ((E[0] + E[1]) / 2 + state_forecast(H)) / 2 * lev.reindex(H.index)
    return M.join(qa, e, 5, B["size"].reindex(H.index))
