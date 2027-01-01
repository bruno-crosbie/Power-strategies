"""Continental day-ahead prices of day D, public at about 12:00 UK on D-1, against the GB auction price fixed at 09:50 UK. See NOTES.md."""
import numpy as np, pandas as pd
import auction as S, model as M

TABLES = ("new", "old")
Z = ["FR", "BE", "NL", "DE_LU", "DK_1", "NO_1", "IE_SEM"]
FX = 0.86                                   # pounds per euro; a constant, the trailing relation takes up any drift
SAFE = 16                                   # decisions before 16:00 UK on D-1 (first two hours of D) do not use the prices of D
REV = ("flow",)                             # input added to the revision; the others of features() were tried and dropped
CAP = 1.0                                   # clip of price inputs, in units of the price level
_C = {}


def _day(H, s, k, n=0):
    """Same hour k delivery days earlier, or the mean of n days ending then."""
    f = None if not n else (lambda W: W.rolling(n, min_periods=n // 2).mean())
    return pd.Series(S._lag(H, s, k, f), H.index)


def _trail(H, X, y, n, last, lam=2.0):
    """Ridge refitted every day on the n days that end `last` delivery days before it."""
    A, Y = np.c_[X.to_numpy(float), np.ones(len(H))], y.to_numpy(float)
    ok = np.isfinite(A).all(axis=1)
    fit = ok & np.isfinite(Y)
    G, p = list(H.groupby("dd").indices.values()), A.shape[1]
    a, b, o = np.zeros((len(G), p, p)), np.zeros((len(G), p)), np.full(len(H), np.nan)
    for i, g in enumerate(G):
        j = g[fit[g]]
        a[i], b[i] = A[j].T @ A[j], A[j].T @ Y[j]
    for i, g in enumerate(G):
        s, e = max(0, i - last + 1 - n), i - last + 1
        if e - s >= 45 and np.trace(a[s:e].sum(0)) > 0:
            o[g] = A[g] @ np.linalg.solve(a[s:e].sum(0) + lam * np.eye(p), b[s:e].sum(0))
    return pd.Series(np.where(ok, o, np.nan), H.index)


def features(H, src):
    e = pd.read_parquet(f"{src}/europe/europe_prices.parquet", columns=["time_utc"] + Z)
    e.index = pd.DatetimeIndex(e.pop("time_utc")).tz_localize(None).astype(H.index.dtype)
    e = e.reindex(pd.date_range(e.index[0], max(e.index[-1], H.index[-1]), freq="h")).ffill(limit=2)
    e = e.fillna(e.shift(24)).reindex(H.index) * FX
    lev = H.da.rolling(168, min_periods=72).mean().shift(11).clip(lower=20)
    F, c = pd.DataFrame(index=H.index), lambda s: (s / lev).clip(-CAP, CAP)
    W = e[["FR", "BE", "NL"]].mean(axis=1)
    sp = H.da - W
    F["spd"] = c(sp - _day(H, sp, 1, 14))                                   # gap against its own two weeks
    R = e.div(lev, axis=0).clip(-1, 4)
    L = pd.DataFrame({"p7": (_day(H, H.da, 1, 7) / lev).clip(-1, 4), "wind": H.wind / 1e4, "ndf": H.ndf / 1e4, "sol": H.sol / 1e4})
    y = (H.da / lev).clip(-1, 4)
    p0, p1 = _trail(H, L, y, 90, 1), _trail(H, pd.concat([L, R], axis=1), y, 90, 1)
    F["res"], F["news"] = (y - p1).clip(-CAP, CAP), (p1 - p0).clip(-CAP, CAP)   # GB price less the one usual for these continental prices
    # cable flow: net imports explained by the sign and size of each gap over 60 days to D-2, so a new or broken cable is learnt within weeks
    T = np.tanh(e.rsub(H.da, axis=0) / 10)
    n = H.nimp / 1e3
    f = _trail(H, T, n, 60, 2)
    F["flow"] = (f - _day(H, f, 2) + _day(H, n, 2) - n.shift(11)).clip(-5, 5)   # implied imports less the last ones seen
    F["flow"] = F.flow.where(_day(H, n, 2).notna())
    late = (H.index - pd.Timedelta(minutes=510)).tz_localize("UTC").tz_convert(S.UK)
    early = pd.Series((late.normalize().tz_localize(None) < H.dd) & (late.hour < SAFE), H.index)
    for k in F:
        F[k] = F[k].where(~early, _day(H, F[k], 1))
    lv = H.dd.map(H.groupby("dd").da.mean().shift(1).rolling(7, min_periods=3).mean()).clip(lower=20)
    d = lambda s: (s / lv).clip(-CAP, CAP)
    F["gap1"], F["con1"] = d(_day(H, sp, 1)), d(_day(H, W, 1) - _day(H, H.da, 1, 7))
    F["res1"] = _day(H, (y - p1).clip(-CAP, CAP), 1)
    return F.fillna(0.0)


def auction(H, k, start, end, B, src):
    """The reference orders, unchanged. Returned here because the bench does not trim its own ones to the scored days of the old table."""
    return {x: B["D"][x] for x in ("ix", "aux", "P")}


def revise(H, k, qa, start, end, B, src):
    F = features(H, src)
    qa = qa.reindex(H.index).fillna(0.0)
    X, lev = M.inputs2(H)
    X = X.join(F[list(REV)])
    a = pd.Timestamp(start) - pd.DateOffset(months=5) if k == "new" else pd.Timestamp(start)
    E = [M.ridge(H, X, lev, a, end, d) for d in (365, 730, 1500)]
    return M.join(qa, M.mix(H, E, lev), 5, M.size2(H, lev))
