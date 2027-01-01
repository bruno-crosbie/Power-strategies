"""Structural auction forecast: distribution of the net imbalance volume (niv) at 09:15 D-1, times the price response to niv.

expected (system price / index blend - auction price) = average over the niv distribution of g(niv, state), at each possible auction price.
The revision is left to the reference: the same structure was tested there and added nothing (NOTES.md).
"""
import numpy as np, pandas as pd
import auction as S, model as M

TABLES = ("new", "old")
DAYS, LAM = 5000, 20                          # all years since 2016; ridge strength of the price response
TAU = np.arange(10) / 10 + 0.05               # points of the niv distribution


def ridge(A, y, lam):
    """Ridge with an unpenalised constant in the last column; the others are scaled, not centred."""
    sd = A.std(0) + 1e-9
    sd[-1] = 1
    Z = A / sd
    R = lam * np.eye(A.shape[1]) * len(y) / 1000
    R[-1, -1] = 0
    return np.linalg.solve(Z.T @ Z + R, Z.T @ y) / sd


def response(n, T):
    """Terms of g. niv in units of 300 MWh, + short: linear on each side of zero, a step at zero, a bend above 300 MWh short.
    Each acts on its own and times every state variable; the state also acts on its own."""
    n = np.clip(n, -4, 4)
    F = np.stack([np.clip(n, 0, None), np.clip(n, None, 0), (n > 0) * 1.0, np.clip(n - 1, 0, None)], -1)
    one = np.ones((len(T), 1))
    return np.c_[(F[:, :, None] * np.c_[one, T][:, None, :]).reshape(len(T), -1), T, one]


def state(X, mu, sd):
    """What sets the size of the move: own auction price against its weekly mean, price level, residual demand and its gap to recent days,
    evening, recent spread, and the niv forecast itself (what the market can already see of the imbalance)."""
    return np.c_[X.p.clip(-2, 2), X.pk_p.clip(-2, 2), X.p7 - 1, X.res / 20 - 1, X.gap / 10, X.h15 + X.h18, X.ds14, mu, np.abs(mu), sd]


def training(H, k, src):
    """Auction inputs and labels. For the new table the years 2016-20 are put in front as extra training days."""
    parts = [H]
    if k == "new":
        o = pd.read_parquet(f"{src}/mega/table_old.parquet")
        parts = [o[o.index < H.index[0]], H]
    out = []
    for h in parts:
        X, at = S.features_a(h)
        y = (((h.sip + h.mid) / 2 - h.da) / at.lev).clip(-1, 1)
        ok = X.drop(columns=["p", "pk_p"]).notna().all(axis=1) & at[["lev", "p7"]].notna().all(axis=1)
        out.append((X.fillna(0.0), S._with_price(X, at, h.da).fillna(0.0), at, y, (h.niv / 300).clip(-4, 4), ok, h.dd))
    return [pd.concat(c) for c in zip(*out)]


def auction(H, k, start, end, B, src):
    X, Xp, at, y, n, ok, dd = training(H, k, src)
    y, n, ok = y.to_numpy(), n.to_numpy(), ok.to_numpy()
    out = []
    for m in M.months(start, end):
        tr = ok & np.isfinite(y) & np.isfinite(n) & (dd < m - pd.Timedelta(days=2)).to_numpy() & (dd >= m - pd.Timedelta(days=DAYS)).to_numpy()
        te = ok & ((dd >= max(m, pd.Timestamp(start))) & (dd < m + pd.offsets.MonthBegin(1)) & (dd <= pd.Timestamp(end))).to_numpy()
        if not te.any() or tr.sum() < 24 * 200:
            continue
        A, Z, q = Xp[tr], X[te].copy(), n[tr]
        centre = S._Ridge().fit(A, q)
        mu = centre.predict(A)
        r = np.minimum(np.abs(q - mu), 4)
        width = S._Ridge().fit(A, r)                                       # mean absolute error of the niv forecast, by state
        lim = lambda v: np.clip(v, 0.3 * r.mean(), 3 * r.mean())
        sd = lim(width.predict(A))
        z = np.quantile((q - mu) / sd, TAU)                                # shape of the standardised error
        b = ridge(response(q, state(A, mu, sd)), y[tr], LAM)
        P = np.empty((te.sum(), len(S.GRID)), "float32")
        for j, g in enumerate(S.GRID):
            Z["p"], Z["pk_p"] = g, g * at.pk[te]
            mt, st = centre.predict(Z), lim(width.predict(Z))
            T = state(Z, mt, st)
            P[:, j] = np.mean([response(mt + st * u, T) @ b for u in z], axis=0)
        out.append((X.index[te], P * at.lev[te].to_numpy()[:, None]))
    ix = out[0][0].append([o[0] for o in out[1:]])
    return dict(ix=ix, aux=at.loc[ix], P=np.concatenate([o[1] for o in out]))


def revise(H, k, qa, start, end, B, src):
    """The reference revision unchanged. Written out because the bench fails when H is shorter than the table B was built on."""
    return M.join(qa, B["e2"].reindex(H.index), 5, B["size"].reindex(H.index))
