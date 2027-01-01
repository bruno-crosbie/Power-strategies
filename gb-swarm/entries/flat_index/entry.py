"""flat_index: trades only the auction against the market index. Every auction position is closed at MID, nothing is left for settlement.

Auction orders come from a ridge on the auction's own price history, trained on mid - da (never on the system price), on all years since 2016.
The label is the mean of mid - da over the four-hour EFA block: MID mixes four-hour block trades into every hour, so the gap between single hours
inside a block is partly made by the index and not a price at which that hour could be closed. LABEL = "hour" keeps the raw hourly gap.
"""
import numpy as np, pandas as pd
import harness, auction as S, model as M

TABLES = ("new", "old")
LABEL = "block"
LO, HI = 3.0, 8.0                     # volume rises from 0 to full between these expected gains, GBP/MWh. A round trip costs 1.50 plus impact
COLS = ["p", "pk_p", "p1", "p7", "we", "loglev", "e0", "e1", "e2", "e3", "e4", "e5"]


def efa(H):
    return ((H.hr + 1) % 24) // 4


def inputs(H):
    X, aux = S.features_a(H)
    for b in range(6):
        X[f"e{b}"] = (efa(H) == b) * 1.0
    y = H.mid - H.da
    if LABEL == "block":
        y = y.groupby([H.dd, efa(H)]).transform("mean")
    return X[COLS], aux, y / aux.lev


def risk(H):
    """Normal over current size of |mid - da| by block, at most 1. Days to D-2."""
    return M.risk(H.assign(sip=H.mid))


def auction(H, k, start, end, B, src):
    X, aux, y = inputs(H)
    A, Y, d = S._with_price(X, aux, H.da), y, H.dd
    if k == "new":                                              # the years before October 2020 are added to the training set only
        O = pd.read_parquet(f"{src}/mega/table_old.parquet")
        Xo, ao, yo = inputs(O)
        A, Y, d = pd.concat([S._with_price(Xo, ao, O.da), A]), pd.concat([yo, Y]), pd.concat([O.dd, d])
    good = (A.notna().all(axis=1) & Y.notna()).to_numpy()
    known = X.notna().all(axis=1) & aux[["lev", "p7"]].notna().all(axis=1)
    i, j = COLS.index("p"), COLS.index("pk_p")
    out = []
    for m in M.months(start, end):
        tr = good & (d < m - pd.Timedelta(days=2)).to_numpy()
        te = known & (H.dd >= max(m, pd.Timestamp(start))) & (H.dd < m + pd.offsets.MonthBegin(1)) & (H.dd <= pd.Timestamp(end))
        if not te.any() or tr.sum() < 24 * 200:
            continue
        R = S._Ridge().fit(A[tr], Y[tr].clip(-1, 1).to_numpy())
        at = aux[te]
        own = R.b[i] / R.sd[i] + at.pk.to_numpy() * R.b[j] / R.sd[j]                    # effect of the hour's own clearing price
        P = (R.predict(X[te].assign(p=0.0, pk_p=0.0))[:, None] + own[:, None] * M.G[None]) * at.lev.to_numpy()[:, None]
        out.append((X.index[te], P))
    ix = out[0][0].append([o[0] for o in out[1:]])
    P = np.concatenate([o[1] for o in out])
    r = risk(H).reindex(ix).fillna(0).to_numpy()[:, None]
    buy = np.clip((np.minimum.accumulate(P, axis=1) - LO) / (HI - LO), 0, 1)
    sell = np.clip((np.minimum.accumulate(-P[:, ::-1], axis=1)[:, ::-1] - LO) / (HI - LO), 0, 1)
    return harness.orders(ix, aux.loc[ix], buy * r, sell * r)


def revise(H, k, qa, start, end, B, src):
    return pd.Series(0.0, H.index)
