"""Network idea, revision only. The operator's wind forecast ignores wind it will switch off, so metered wind falls short of it, more so in high wind.
That expected shortfall is learnt from the last 180 days and replaces the raw wind level; the wind error keeps only the part the shortfall does not explain.
The network file and the unit records are not used: every input built from them lowered the result (NOTES.md)."""
import numpy as np, pandas as pd
import model as M

TABLES = ("new", "old")
KNOT, DAYS, LAM = (4e3, 8e3, 12e3, 16e3), 180, 20.0


def shortfall(H):
    """Metered wind minus the forecast of 8.5 h before, MW, and its expected value given the forecast. Fitted monthly on the 180 days to D-3."""
    w = H.windB
    err = (H.windo - w).clip(-6000, 6000)
    x = w.fillna(0).to_numpy()
    A = np.c_[np.ones(len(x)), x / 1e4, *[np.clip(x - k, 0, None) / 1e4 for k in KNOT]]
    R = LAM * np.eye(A.shape[1]); R[0, 0] = 0
    out, v, ok = pd.Series(np.nan, H.index), err.to_numpy(float), (w.notna() & err.notna()).to_numpy()
    for m in M.months(H.dd.min(), H.dd.max()):
        tr = ok & (H.dd < m - pd.Timedelta(days=2)).to_numpy() & (H.dd >= m - pd.Timedelta(days=DAYS)).to_numpy()
        te = (w.notna() & (H.dd >= m) & (H.dd < m + pd.offsets.MonthBegin(1))).to_numpy()
        if te.any() and tr.sum() > 24 * 60:
            out[te] = A[te] @ np.linalg.solve(A[tr].T @ A[tr] + R, A[tr].T @ v[tr])
    return err, out


def auction(H, k, start, end, B, src):
    """The reference orders, unchanged. Given here because the bench passes a revision-only entry the reference fills on the uncut index, which fails on the old table."""
    return B["D"]


def revise(H, k, qa, start, end, B, src):
    X, lev = M.inputs2(H)
    err, e0 = shortfall(H)
    X = X.drop(columns=["wind", "werr", "werr4"])
    X["bias"] = e0.fillna(0) / 1e3
    u = (err - e0).shift(11) / 1e3                              # hour starting 11 h earlier: metered wind known 75 min after it ends
    X["err0"], X["err4"] = u.fillna(0), u.rolling(4, min_periods=1).mean().fillna(0)
    a = (pd.Timestamp(start).replace(day=1) - pd.DateOffset(months=5)) if k == "new" else start      # as the reference: months before the start set the mix
    E = [M.ridge(H, X, lev, a, end, d) for d in (365, 730, 1500)]
    return M.join(qa.reindex(H.index), M.mix(H, E, lev), 5, B["size"].reindex(H.index))
