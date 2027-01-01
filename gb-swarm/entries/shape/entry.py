"""Trade the shape of the day: fixed volumes, long the hours expected to be cheap against the day's own average and short the dear ones.

Forecast = expected (system price - auction price) less its mean over the day. Orders carry no price view: the same MW at every price of the grid,
so the net volume of the day is known at 09:15 and cannot drift when the whole day clears high or low.
"""
import os
import numpy as np, pandas as pd
import lightgbm as lgb
import auction as S

TABLES = ("new", "old")
LO, HI = 3.0, 8.0            # GBP/MWh of expected shape gain: no volume below LO, full volume at HI
LAGGED = ["p1", "p7", "dm2", "dm14", "ds14", "res", "res7", "ramp", "wind", "sol", "ndf", "wind_1", "ndf_1", "sol_1", "nimp2", "gas2"]


def centre(H, s):
    return s - s.groupby(H.dd).transform("mean")


def target(H, lev):
    return centre(H, ((H.sip - H.da) / lev).clip(-1, 1))


def features(H):
    """Known at 09:15 on the day before. Every column sums to about zero over a day, so only the shape can be learnt."""
    X0, aux = S.features_a(H)
    X = pd.DataFrame({c: centre(H, X0[c].clip(-50, 50)) for c in LAGGED})
    r60 = S._lag(H, ((H.sip - H.da) / aux.lev).clip(-1, 1), 2, lambda W: W.rolling(60, min_periods=30).mean())
    X["ds60"], X["rank"] = centre(H, pd.Series(r60, H.index)), centre(H, X0.res.groupby(H.dd).rank() / 24)
    usual = X0.res_x.rolling(24 * 60, min_periods=480).mean()
    day = dict(res=((X0.res_x - usual) / 5).clip(-3, 3), wind=(X0.wind_d - 8) / 5, we=X0.we - 2 / 7, sin=X0["sin"], cos=X0["cos"], ds=X0.d2ds.clip(-1, 1),
               niv=X0.d2niv.clip(-2, 2), on=X0.oniv.clip(-2, 2), gap=(X0.gap / 5).clip(-3, 3))
    block = ((H.hr + 1) % 24) // 4
    for j in range(6):
        d = (block == j) * 1.0 - 1 / 6
        X[f"b{j}"] = d
        for n, v in day.items():
            X[f"b{j}_{n}"] = d * v
    for j in range(4):
        X[f"in{j}"] = ((H.hr + 1) % 4 == j) * 1.0 - 0.25
    return X, aux


def fit_predict(X, y, Z):
    g = [lgb.LGBMRegressor(n_estimators=120, learning_rate=0.03, num_leaves=8, min_child_samples=400, subsample=0.5, subsample_freq=1, colsample_bytree=0.3,
                           reg_lambda=20, n_jobs=1, verbose=-1, random_state=s).fit(X, y).predict(Z) for s in range(2)]
    return (S._Ridge().fit(X, y.to_numpy()).predict(Z) + np.mean(g, axis=0)) / 2


def forecast(H, k, start, end, src):
    """Expected shape gain in GBP/MWh, refitted on the first of each month on everything since 2016 up to D-3."""
    X, aux = features(H)
    T, Y, D = [X], [target(H, aux.lev)], [H.dd]
    if k == "new" and os.path.exists(f"{src}/mega/table_old.parquet"):
        O = pd.read_parquet(f"{src}/mega/table_old.parquet")
        x, a = features(O)
        T, Y, D = [x] + T, [target(O, a.lev)] + Y, [O.dd] + D
    T, Y, D = pd.concat(T), pd.concat(Y), pd.concat(D)
    ok, now = T.notna().all(axis=1) & Y.notna(), X.notna().all(axis=1)
    q, start, end = pd.Series(np.nan, H.index), pd.Timestamp(start), pd.Timestamp(end)
    for m in pd.date_range(start.replace(day=1), end, freq="MS"):
        tr = ok & (D < m - pd.Timedelta(days=2))
        te = now & (H.dd >= max(m, start)) & (H.dd < m + pd.offsets.MonthBegin(1)) & (H.dd <= end)
        if te.any() and tr.sum() > 24 * 200:
            q[te] = fit_predict(T[tr], Y[tr], X[te])
    return centre(H, q * aux.lev).fillna(0.0), aux


def auction(H, k, start, end, B, src):
    import harness
    e, aux = forecast(H, k, start, end, src)
    v = (np.sign(e) * (e.abs() - LO).clip(lower=0) / (HI - LO)).clip(-1, 1)
    v = (v * aux["size"]).fillna(0.0)                                         # less volume where recent prices of the hour were far above the week's level
    ix = H.index[(H.dd >= pd.Timestamp(start)) & (H.dd <= pd.Timestamp(end)) & aux[["lev", "p7"]].notna().all(axis=1)]
    v = v.reindex(ix).to_numpy()[:, None] * np.ones((1, len(S.GRID)))
    return harness.orders(ix, aux.loc[ix], v.clip(min=0), (-v).clip(min=0))


def revise(H, k, qa, start, end, B, src):
    """The book is held to settlement. Rebalancing and a shape forecast of system price minus MID were tried and lowered the result (NOTES)."""
    return qa
