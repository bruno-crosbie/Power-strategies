"""Long memory: forecasters trained on every year since 2016 with recent days weighted more, averaged over different learner types."""
import multiprocessing as mp, sys, types
import numpy as np, pandas as pd
import auction as S, model as M

TABLES = ("new", "old")
# hl: half-life of the day weights in days; sim: width of the similarity weight in log price level (None = off);
# vol: target and price gap divided by the recent normal size of the gap as well; learn: learner types averaged
A = dict(hl=1460, sim=None, vol=False, learn=("ridge", "gbm", "et"))
R = dict(hl=730, sim=None, vol=True, learn=("ridge", "gbm", "et"))
EMB = ["sol", "ewind", "sol_d", "ewind_d", "sol_1", "ewind_1", "srev", "imb", "imb4"]      # absent (zero) before Oct 2020
WORKERS = 2


def past(k, src):
    return pd.read_parquet(f"{src}/mega/table_old.parquet") if k == "new" else None


def volscale(H, y):
    """Normal size of the scaled gap: mean over 60 days to D-2 by four-hour block."""
    bl = ((H.hr + 1) % 24) // 4
    w = y.abs().clip(upper=1).groupby([H.dd, bl]).mean().unstack()
    s = w.rolling(60, min_periods=30).mean().shift(2)
    return pd.Series(s.stack().reindex(pd.MultiIndex.from_arrays([H.dd, bl])).to_numpy(), H.index).clip(0.03, 0.6)


def setup_a(H):
    X, aux = S.features_a(H)
    y = {"sip": (H.sip - H.da) / aux.lev, "bl": ((H.sip + H.mid) / 2 - H.da) / aux.lev}
    ok = X.drop(columns=["p", "pk_p"]).notna().all(axis=1) & aux[["lev", "p7"]].notna().all(axis=1)
    return S._with_price(X, aux, H.da), aux, y, ok, volscale(H, y["sip"])


def setup_b(H):
    X, lev = M.inputs2(H)
    y = {"sip": (H.sip - H.mid) / lev}
    return X, pd.DataFrame({"lev": lev}), y, X.notna().all(axis=1) & lev.notna(), volscale(H, y["sip"])


def stack(f, H, old):
    """Each table gets its own lags, so the missing year is a gap and not a jump."""
    T = [f(t) + (t.dd, pd.Series(float(t is H), t.index)) for t in ([H] if old is None else [old, H])]
    c = lambda j: pd.concat([t[j] for t in T])
    X, new = c(0), c(6)
    return X, c(1), {k: pd.concat([t[2][k] for t in T]) for k in T[0][2]}, c(3), c(4), c(5), new


def wridge(X, y, w, lam=50):
    mu = (w[:, None] * X).sum(0) / w.sum(); sd = np.sqrt((w[:, None] * (X - mu) ** 2).sum(0) / w.sum()) + 1e-9
    Z = np.c_[(X - mu) / sd, np.ones(len(X))]
    P = lam * np.eye(Z.shape[1]) * w.sum() / 1000; P[-1, -1] = 0
    b = np.linalg.solve((Z * w[:, None]).T @ Z + P, Z.T @ (w * y))
    return lambda Q: ((Q - mu) / sd) @ b[:-1] + b[-1]


def fit(kind, X, y, w, cols, seed=0):
    if kind == "ridge":
        return wridge(X, y, w)
    if kind == "gbm":
        import lightgbm as lgb
        mono = [-1 if c in ("p", "pk_p") else 0 for c in cols]
        g = [lgb.LGBMRegressor(n_estimators=150, learning_rate=0.03, num_leaves=8, min_child_samples=300, subsample=0.5, subsample_freq=1, colsample_bytree=0.4,
                               reg_lambda=20, n_jobs=1, verbose=-1, random_state=s, monotone_constraints=mono).fit(X, y, sample_weight=w) for s in range(3)]
        return lambda Q: np.mean([k.booster_.predict(Q) for k in g], axis=0)
    from sklearn.ensemble import ExtraTreesRegressor
    e = ExtraTreesRegressor(120, min_samples_leaf=100, max_features=0.4, bootstrap=True, max_samples=0.4, n_jobs=1, random_state=0).fit(X.astype("float32"), y, sample_weight=w)
    return lambda Q: e.predict(Q.astype("float32"))


_J = None


def _month(m):
    (X, aux, y, ok, vs, dd, new), c, start, end, grid = _J
    day = pd.Timedelta(days=1)
    yy = pd.concat(y.values(), axis=1).notna().all(axis=1)
    tr = (ok & yy & (dd < m - 2 * day)).to_numpy()
    te = (ok & (new > 0) & (dd >= max(m, start)) & (dd < m + pd.offsets.MonthBegin(1)) & (dd <= end)).to_numpy()
    if not te.any() or tr.sum() < 24 * 200:
        return None
    w = np.exp2(-((m - dd[tr]) / day).to_numpy() / c["hl"])
    if c["sim"]:
        l = np.log(aux.lev); now = l[tr].iloc[-24 * 30:].median()
        w = w * (0.1 + np.exp(-0.5 * ((l[tr] - now) / c["sim"]).to_numpy() ** 2))
    w = w / w.mean()
    V, cols = X.to_numpy(float).copy(), list(X.columns)
    has = tr & (new > 0).to_numpy()
    for j in [cols.index(k) for k in EMB if k in cols]:                 # centred where known, so that zero means 'average' in the old years
        V[:, j] = np.where(new > 0, V[:, j] - (V[has, j].mean() if has.any() else 0), 0)
    s = vs.fillna(0.15).to_numpy() if c["vol"] else np.ones(len(V))
    top = 4 if c["vol"] else 1
    out = {}
    for kind in c["learn"]:
        F = [fit(kind, V[tr], (y[k].to_numpy()[tr].clip(-1, 1) / s[tr]).clip(-top, top), w, cols) for k in (y if kind == "ridge" else list(y)[-1:])]
        f = lambda Q: np.mean([g(Q) for g in F], axis=0)
        if grid:
            G, Q, P = M.G, V[te], np.empty((te.sum(), len(M.G)), "float32")
            pk = aux.pk.to_numpy()[te]
            for j, g in enumerate(G):
                Q = Q.copy(); Q[:, 0], Q[:, 1] = g, g * pk
                P[:, j] = f(Q)
        else:
            P = f(V[te])[:, None]
        out[kind] = P * (s[te] * aux.lev.to_numpy()[te])[:, None]
    return X.index[te], out


def walk(T, c, start, end, grid):
    global _J
    sys.modules.setdefault(__name__, types.ModuleType(__name__))._month = _month      # the bench does not register the entry; the workers need its name
    _J = (T, c, pd.Timestamp(start), pd.Timestamp(end), grid)
    with mp.get_context("fork").Pool(WORKERS) as pool:
        o = [x for x in pool.map(_month, M.months(start, end), chunksize=1) if x is not None]
    ix = o[0][0].append([x[0] for x in o[1:]])
    return ix, {k: np.concatenate([x[1][k] for x in o]) for k in c["learn"]}


def auction(H, k, start, end, B, src, c=A):
    T = stack(setup_a, H, past(k, src))
    ix, P = walk(T, c, start, end, True)
    return dict(ix=ix, aux=T[1][T[6] > 0].loc[ix], P=np.mean(list(P.values()), axis=0))


def expected(H, k, start, end, B, src, c=R):
    """Expected system price minus index, GBP/MWh: half the reference forecast, half this one."""
    T = stack(setup_b, H, past(k, src))
    ix, P = walk(T, c, start, end, False)
    e = pd.Series(np.mean(list(P.values()), axis=0)[:, 0], ix).reindex(H.index)
    return (e.fillna(B["e2"]) + B["e2"].reindex(H.index)) / 2


def revise(H, k, qa, start, end, B, src):
    return M.join(qa, expected(H, k, start, end, B, src), 5, B["size"].reindex(H.index))
