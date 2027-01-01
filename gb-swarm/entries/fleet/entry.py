"""Fleet state (room on running gas plant, price of the next MW, batteries, accepted volumes) tells how far the system price can move on each side.
It says little about the direction, so the reference forecasts are kept and the fleet only sets the size: less where the side that hurts is steep."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auction as S, model as M
from fleet import fleet

TABLES = ("new", "old")
K = 11                                                              # as the reference: hours that ended 90 minutes before the revision
S0, LOW, HIGH, DAYS = 25.0, 0.4, 4.0, 1500                          # GBP/MWh of expected adverse distance at which the reference size is used
POWER, SIDES, AUCTION, REVISE, TILT, FLEET = 1.0, False, True, True, True, True


def state(H, src, stage, fleet_on=True):
    """Fleet inputs per hour. Revision: recent hours (r), and the same hour a day before (d). Auction: 00:00-08:00 UK on the morning of the
    auction (r), and the same hour two days before (d)."""
    F = fleet(src).reindex(H.index)
    F = F.fillna(F.rolling(168, min_periods=1).mean())
    Z = pd.DataFrame(index=H.index)
    if stage == "B":
        lev = H.da.rolling(168, min_periods=72).mean().shift(K).clip(lower=20)
        r, d = (lambda s: s.shift(K).rolling(4, min_periods=1).mean()), (lambda s: s.shift(24))
    else:
        lev = S.features_a(H)[1].lev
        r, d = (lambda s: S._morning(H, s)), (lambda s: pd.Series(S._lag(H, s, 2), H.index))
    gap = {"u5": F.up500 - H.mid, "d5": H.mid - F.dn500, "uu": F.up2000 - F.up500, "dd": F.dn500 - F.dn2000}
    for c, s in gap.items():
        Z[c + "r"], Z[c + "d"] = (r(s) / lev).clip(-1, 2), (d(s) / lev).clip(-1, 2)
    bat = F.bat / F.batmel.clip(lower=50)
    size = {"head": F["head"] / 1e3, "foot": F.foot / 1e4, "run": F.run / 20, "idle": F.idle / 1e4, "bat": bat, "ov": F.ov / 1e3, "bv": F.bv / 1e3,
            "ovg": F.ov_g / 1e3, "bvg": F.bv_g / 1e3}
    for c, s in size.items():
        Z[c + "r"], Z[c + "d"] = r(s), d(s)
    res = H.dem - H.windo                                           # self-dispatch surprise: gas schedule against its usual share of demand less wind
    Z["self"] = r(F.foot - res * (F.foot.rolling(168, min_periods=72).sum() / res.rolling(168, min_periods=72).sum())) / 5e3
    return Z.clip(-5, 5).fillna(0.0) * float(fleet_on)


def _fits(H, X, ys, start, end):
    """Monthly ridge for each target. Labels stop three days before the month."""
    ok, q = X.notna().all(axis=1), {k: pd.Series(np.nan, H.index) for k in ys}
    for m in M.months(start, end):
        tr = ok & (H.dd < m - pd.Timedelta(days=2)) & (H.dd >= m - pd.Timedelta(days=DAYS)) & (H.index >= "2019-01-10")
        te = ok & (H.dd >= m) & (H.dd < m + pd.offsets.MonthBegin(1)) & (H.dd <= pd.Timestamp(end))
        for k, y in ys.items():
            w = tr & y.notna()
            if te.any() and w.sum() > 24 * 200:
                q[k][te] = S._Ridge().fit(X[w], y[w].to_numpy()).predict(X[te])
    return q


def danger(H, start, end, src, stage):
    """Expected distance, GBP/MWh, of the system price above (up) and below (dn) the price at which the position is taken."""
    if stage == "B":
        X, lev = S.features_b(H); ref = H.mid
    else:
        X, aux = S.features_a(H); lev, ref = aux.lev, H.da
        X = X.drop(columns=["p", "pk_p"])
    y = ((H.sip - ref) / lev).clip(-1.5, 1.5)
    q = _fits(H, pd.concat([X, state(H, src, stage, FLEET)], axis=1), {"up": y.clip(lower=0), "dn": (-y).clip(lower=0)}, start, end)
    up, dn = (q[k].clip(0.02, 1) * lev for k in ("up", "dn"))
    return (2 * up, 2 * dn) if SIDES else (up + dn, up + dn)


PRICE = [x + t for x in ("u5", "d5", "uu", "dd") for t in "rd"]


def tilt(H, start, end, src):
    """The reference revision forecast with the price of the next MW up and down added."""
    X, lev = M.inputs2(H)
    X = pd.concat([X, state(H, src, "B", FLEET)[PRICE]], axis=1)
    X[H.index < "2019-01-10"] = np.nan                              # the panel starts in 2019: no training on empty inputs
    return pd.concat([M.ridge(H, X, lev, start, end, d) for d in (365, 730, 1500)], axis=1).mean(axis=1)


def scale(s):
    return ((s / S0) ** POWER).clip(LOW, HIGH).fillna(1.0)          # no fleet history yet: the reference size


def auction(H, k, start, end, B, src):
    D = B["D"]
    ix, at, P = D["ix"], D["aux"], D["P"]
    if not AUCTION:
        return D
    up, dn = (scale(s).reindex(ix).to_numpy()[:, None] for s in danger(H, start, end, src, "A"))
    r = M.risk(H).reindex(ix).fillna(0).to_numpy()[:, None]
    f = lambda e, s: np.clip((e - M.LO) / (M.HI - M.LO) / s, 0, 1) * r
    qs = f(-P, up) * ~at.tight.to_numpy()[:, None]
    return dict(ix=ix, aux=at, qb=np.minimum.accumulate(f(P, dn), axis=1), qs=np.minimum.accumulate(qs[:, ::-1], axis=1)[:, ::-1])


def revise(H, k, qa, start, end, B, src):
    e = B["e2"].reindex(H.index)
    if TILT:
        e = ((e + tilt(H, start, end, src)) / 2).fillna(e)
    if not REVISE:
        return M.join(qa, e, 5, B["size"].reindex(H.index))
    up, dn = danger(H, start, end, src, "B")
    return M.join(qa, e, 5 * np.where(e > 0, scale(dn), scale(up)), B["size"].reindex(H.index))
