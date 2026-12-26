"""The combined strategy: forecasts for each stage, the position rule that joins them, and the profit with own impact.

Positions are per MW of limit, + bought, - sold. Nothing here sees a value later than the decision time of its stage (see table.py).
"""
import multiprocessing as mp
import os
os.environ.setdefault("DESK_UNLOCK", "lead")
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import numpy as np, pandas as pd
import auction as S
import desk

G, HERE = S.GRID, os.path.dirname(os.path.abspath(__file__))
C_DA, C_MID, SLOPE, PASS = 0.50, 1.00, 0.0025, 0.84
LO, HI = 1.0, 4.0                                       # stage 1: volume rises from 0 to full between these expected gains, GBP/MWh
WX = {"A": ["grA", "gwA", "msA"], "B": ["grB", "gwB", "msB"], "C": ["grC", "gwC", "msC"]}


def months(a, b):
    return pd.date_range(pd.Timestamp(a).replace(day=1), b, freq="MS")


# ---------------------------------------------------------------- stage 1
def risk(H):
    """Normal over current gap between system and auction price by four-hour block, at most 1. Days to D-2."""
    bl = ((H.hr + 1) % 24) // 4
    cap = 3 * H.da.rolling(168, min_periods=72).mean().clip(lower=20)
    w = (H.sip - H.da).abs().clip(upper=cap).groupby([H.dd, bl]).mean().unstack()
    s = w.rolling(120, min_periods=60).mean().shift(2)
    r = (s.rolling(365, min_periods=120).median() / s).clip(upper=1)
    return pd.Series(r.stack().reindex(pd.MultiIndex.from_arrays([H.dd, bl])).to_numpy(), H.index)


_J = None


def _month1(m):
    X, aux, Xp, y, known, dd, start, end, days = _J
    tr = known & y["bl"].notna() & (dd < m - pd.Timedelta(days=2)) & (dd >= m - pd.Timedelta(days=days))
    te = known & (dd >= max(m, start)) & (dd < m + pd.offsets.MonthBegin(1)) & (dd <= end)
    if not te.any() or tr.sum() < 24 * 200:
        return None
    R = [S._Ridge().fit(Xp[tr], y[k][tr].clip(-1, 1).to_numpy()) for k in ("sip", "bl")]
    T = S._gbm(Xp[tr], y["bl"][tr].clip(-1, 1).to_numpy())
    Xt, at, P = X[te], aux[te], np.empty((te.sum(), len(G)), "float32")
    for j, g in enumerate(G):
        Z = Xt.copy()
        Z["p"], Z["pk_p"] = g, g * at.pk
        P[:, j] = (np.mean([k.predict(Z) for k in R], axis=0) + np.mean([k.predict(Z) for k in T], axis=0)) / 2
    return Xt.index, P * at.lev.to_numpy(np.float32)[:, None]


def stage1(H, start, end, extra=(), days=1500, workers=4):
    """Expected system price minus auction price at each possible auction price. Trained on the first published system price."""
    X, aux = S.features_a(H)
    for c in extra:
        X[c] = (H["stack"] - aux.p7) / aux.lev if c == "stack" else H[c]
    if extra:
        X[list(extra)] = X[list(extra)].fillna(0.0)
    Xp = S._with_price(X, aux, H.da)
    y = {"sip": (H.sip - H.da) / aux.lev, "bl": ((H.sip + H.mid) / 2 - H.da) / aux.lev}
    known = X.drop(columns=["p", "pk_p"]).notna().all(axis=1) & aux[["lev", "p7"]].notna().all(axis=1)
    global _J
    _J = (X, aux, Xp, y, known, H.dd, pd.Timestamp(start), pd.Timestamp(end), days)
    with mp.get_context("fork").Pool(workers) as pool:                    # each month is fitted on its own
        out = [o for o in pool.map(_month1, months(start, end), chunksize=1) if o is not None]
    ix = out[0][0].append([o[0] for o in out[1:]])
    return dict(ix=ix, P=np.concatenate([o[1] for o in out]), aux=aux.loc[ix])


def curve(D, H, scale=None):
    """Filled MW at the auction price that cleared, and the expected gain at that price. The curve itself is fixed at 09:15."""
    at, ix = D["aux"], D["ix"]
    P = D["P"] if scale is None else D["P"] * scale.reindex(ix).fillna(1).to_numpy()[:, None]
    qb = np.clip((np.minimum.accumulate(P, axis=1) - LO) / (HI - LO), 0, 1)
    qs = np.clip((np.minimum.accumulate(-P[:, ::-1], axis=1)[:, ::-1] - LO) / (HI - LO), 0, 1)
    da = H.da.reindex(ix)
    g = ((da - at.p7) / at.lev).to_numpy()
    n, up, dn = np.arange(len(g)), np.searchsorted(G, g - 1e-9), np.searchsorted(G, g + 1e-9, side="right") - 1
    ok = np.isfinite(g)
    b = np.where((up < len(G)) & ok, qb[n, np.clip(up, 0, len(G) - 1)], 0)
    s = np.where((dn >= 0) & ok, qs[n, np.clip(dn, 0, len(G) - 1)], 0)
    s = np.where(at.tight, 0, s)
    e = np.where(ok, D["P"][n, np.clip(np.searchsorted(G, np.nan_to_num(g)), 0, len(G) - 1)], np.nan)
    r = risk(H).reindex(ix).fillna(0).to_numpy()
    return pd.Series(np.round((b - s) * r, 2), ix).reindex(H.index).fillna(0.0), pd.Series(e, ix).reindex(H.index)


# ---------------------------------------------------------------- stages 2 and 3
def inputs2(H, extra=(), gain=None):
    X, lev = S.features_b(H)
    for c in extra:
        X[c] = H[c].fillna(0.0)
    if gain is not None:
        X["gain"] = (gain / lev).clip(-1, 1).fillna(0.0)
    return X, lev


def inputs3(H, X, lev):
    X = X.copy()
    X["n0"], X["n4"], X["n16"] = H.nivC0 / 300, H.nivC4 / 300, H.nivC16 / 300
    X["s4"], X["s16"] = (H.spC4 / lev).clip(-1, 1), (H.spC16 / lev).clip(-1, 1)
    X["we"], X["wr"] = H.werrC / 1e3, (H.windC - H.windB) / 1e3
    for c in WX["C"][:2] + ["outC"]:
        if c in H:
            X[c] = H[c].fillna(0.0)
    return X


def ridge(H, X, lev, start, end, days):
    """Expected system price minus MID, GBP/MWh, refitted on the first of each month on the last `days` days."""
    y, ok = (H.sip - H.mid) / lev, X.notna().all(axis=1) & lev.notna()
    q = pd.Series(np.nan, H.index)
    for m in months(start, end):
        tr = ok & y.notna() & (H.dd < m - pd.Timedelta(days=2)) & (H.dd >= m - pd.Timedelta(days=days))
        te = ok & (H.dd >= max(m, pd.Timestamp(start))) & (H.dd < m + pd.offsets.MonthBegin(1)) & (H.dd <= pd.Timestamp(end))
        if te.any() and tr.sum() > 24 * 200:
            q[te] = S._Ridge().fit(X[tr], y[tr].clip(-1, 1).to_numpy()).predict(X[te])
    return q * lev


def _daily(H, *s):
    return [pd.Series(np.asarray(x, float), H.index).groupby(H.dd).sum() for x in s]


def slope(H, e, y, lev, days):
    """Slope of outcome on forecast over the last `days` days to D-2, between 0 and 1. No history: 1."""
    ok = e.notna() & y.notna()
    e, y = (e / lev).where(ok, 0.0), (y / lev).clip(-1, 1).where(ok, 0.0)
    a, b = _daily(H, e * y, e * e)
    roll = lambda x: x.rolling(days, min_periods=60).sum().shift(2)
    return H.dd.map((roll(a) / roll(b)).clip(0, 1)).fillna(1.0)


def mix(H, E, lev, days=365):
    """Forecasts averaged with weights equal to their R squared over the last `days` days, or equally when none is above zero."""
    y = ((H.sip - H.mid) / lev).clip(-1, 1)
    W = []
    for e in E:
        ok = e.notna() & y.notna()
        a, b = _daily(H, ((y - e / lev) ** 2).where(ok, 0.0), (y ** 2).where(ok, 0.0))
        roll = lambda x: x.rolling(days, min_periods=60).sum().shift(2)
        W.append(H.dd.map((1 - roll(a) / roll(b)).clip(lower=0)).fillna(0.0))
    t = sum(W)
    return sum(e.fillna(0) * np.where(t > 0, w / t.where(t > 0, 1), 1 / len(E)) for e, w in zip(E, W)).where(E[0].notna())


def join(q, e, full, size, cost=C_MID):
    """New position given the one held. Best q for gain e per MWh, quadratic risk (full size at a gain of `full`) and the cost of moving:
    move only when the gain at the present position exceeds the cost, and stop where it equals the cost."""
    k = full                                            # gain - k * q is the value of one more MW
    up, dn = (e - cost) / k, (e + cost) / k
    new = np.where(q < up, up, np.where(q > dn, dn, q))
    new = np.clip(new, -size, size)
    return pd.Series(np.where(e.notna(), new, q), q.index).round(2)


def size2(H, lev):
    return (lev / H.da.clip(lower=1)).clip(upper=1).fillna(1.0)


# ---------------------------------------------------------------- profit
_T = pd.read_csv(f"{HERE}/impact.csv")
_MW = np.r_[-50, -20, -10, -5, 0, 5, 10, 20, 50].astype(float)
_M = np.insert(_T[[str(int(k)) for k in _MW if k]].to_numpy(float), 4, 0.0, axis=1)
_B = np.r_[_T.niv_low, _T.niv_high.iloc[-1]]


def impact(H, mw):
    """Change of the system price caused by a position of `mw` (signed) left open, from the measured table."""
    out = np.zeros(len(H))
    for c in ("niv0", "niv1"):
        k = np.clip(np.searchsorted(_B, H[c].to_numpy()) - 1, 0, len(_T) - 1)
        for j in range(len(_T)):
            m = k == j
            out[m] += np.interp(mw[m], _MW, _M[j]) / 2
    return out


def profit(H, qa, q2, mw=10, q3=None, fill3=None, cost=1.0):
    """Hourly parts in GBP. qa after the auction, q2 after the revision, q3 after the late revision at price fill3."""
    s, m, d = H.sipf, H.mid, H.da
    ok = s.notna() & d.notna()
    qa = qa.where(ok, 0.0)
    q2 = q2.where(ok & m.notna(), qa)
    last = q2 if q3 is None else q3.where(ok & fill3.notna(), q2)
    o = pd.DataFrame({"dd": H.dd, "qa": qa, "q2": q2, "q": last})
    o["auction"] = (qa * (s - d)).fillna(0) * mw
    o["revision"] = ((q2 - qa) * (s - m)).fillna(0) * mw
    o["late"] = 0.0 if q3 is None else ((last - q2) * (s - fill3)).fillna(0) * mw
    o["impact"] = last.to_numpy() * mw * impact(H, last.to_numpy() * mw) - SLOPE * (qa * mw) ** 2 * (mw > 1)
    if mw <= 1:
        o["impact"] = 0.0
    move = (q2 - qa).abs() + (last - q2).abs()
    o["cost"] = cost * (C_DA * qa.abs() + C_MID * move) * mw
    o["mwh"] = (qa.abs() + move) * mw
    o["gross"] = o[["auction", "revision", "late", "impact"]].sum(axis=1)
    o["net"] = o.gross - o.cost
    return o


def daily(o, a, b):
    return o.groupby("dd")[["auction", "revision", "late", "impact", "gross", "cost", "mwh", "net"]].sum().reindex(pd.date_range(a, b), fill_value=0.0)


def score(o, a, b):
    d = daily(o, a, b)
    r = desk.score(d, start=a, end=b)
    y = len(d) / 365.25
    return dict(net=round(r["net"]), per_year=round(r["net"] / y), per_mwh=round(r["net_per_mwh"], 2), t=round(r["t"], 2), sharpe=round(r["sharpe"], 2),
                drawdown=round(r["max_drawdown"]), worst=round(r["worst"]), double_cost=round(r["net_double_cost"]), no_best5=round(r["net_ex_best"]),
                half1=round(r["half1"]), half2=round(r["half2"]), mwh=round(r["mwh"]), up_days=round(float((d.net > 0).sum() / max((d.net != 0).sum(), 1)), 3),
                by_year={int(k): round(v) for k, v in d.net.groupby(d.index.year).sum().items()})
