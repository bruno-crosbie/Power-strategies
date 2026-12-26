"""First-phase yearly node forecast with the sampling fault fixed. Used only for baseline B, not by the frozen version."""
from strategy import *
from strategy import _norm

# ---------------------------------------------------------------- B: LightGBM forecast
NAMES = "s1 s3 s7 s14 s30 s90 s360 sly sa7 sa30 v30 v360 d1 d7 d30 dl7 l1 l30 r1 r7 r30 blk".split(); V360 = NAMES.index("v360")


def _feats(P, d0, d1):
    b = max(0, d0 - 400); sp = P.h["sp"][b:d1]; ok = np.isfinite(sp); sp, dc, dl = [np.nan_to_num(P.h[k][b:d1]) for k in ("sp", "dac", "dal")]
    rc = dc + dl - sp; i = np.arange(d0 - b, d1 - b); F = {}
    cum = lambda x: np.concatenate([np.zeros((1,) + x.shape[1:]), np.cumsum(x, 0, dtype="float64")])
    def mean(c, w, lag): e = i - lag + 1; return ((c[np.maximum(e, 0)] - c[np.maximum(e - w, 0)]) / w).astype("float32")
    c = cum(sp)
    for w in (1, 3, 7, 14, 30, 90, 360): F[f"s{w}"] = mean(c, w, LAG)
    F["sly"] = mean(c, 31, 350)
    for w in (7, 30): F[f"sa{w}"] = np.repeat(F[f"s{w}"].mean(2, keepdims=True), 4, 2)
    c = cum(sp * sp); F["v30"] = np.sqrt(np.maximum(mean(c, 30, LAG), 0)); F["v360"] = np.sqrt(np.maximum(mean(c, 360, LAG), 0))
    c = cum(dc); F["d1"], F["d7"], F["d30"], F["dl7"] = mean(c, 1, 1), mean(c, 7, 1), mean(c, 30, 1), mean(c, 7, LAG)
    c = cum(dl); F["l1"], F["l30"] = mean(c, 1, 1), mean(c, 30, 1)
    c = cum(rc); F["r1"], F["r7"], F["r30"] = mean(c, 1, LAG), mean(c, 7, LAG), mean(c, 30, LAG)
    F["blk"] = np.broadcast_to(np.arange(4, dtype="float32"), F["s1"].shape)
    live = np.stack([ok[max(0, k - LAG - 29):k - LAG + 1].all((0, 2)) for k in i])
    return np.stack([F[k] for k in NAMES], -1), live


def _draw(h, day):
    """uniform number per node and block from the node's name and the date only, so later files cannot change it (first-phase fault)"""
    x = h[:, None] ^ (np.uint64(day * 4) + np.arange(4, dtype="uint64")) * np.uint64(0x9E3779B97F4A7C15)
    for m, s in ((0xBF58476D1CE4E5B9, 30), (0x94D049BB133111EB, 27)): x = (x ^ (x >> np.uint64(s))) * np.uint64(m)
    return (x ^ (x >> np.uint64(31))) / 2. ** 64


def _forecast(P, a, b, frac=.06, years=3, clip=60.):
    """train on the three years ending LAG days before `a`, forecast a..b-1"""
    import lightgbm as lgb
    par = dict(objective="regression", num_leaves=31, learning_rate=.05, min_data_in_leaf=2000, feature_fraction=.5, bagging_fraction=.5, bagging_freq=1,
               lambda_l2=10, num_threads=1, verbose=-1, seed=1, deterministic=True, force_row_wise=True)
    XX, Y = [], []; end = a - LAG + 1
    for s in range(max(100, a - LAG - 365 * years), end, 60):
        e = min(end, s + 60); X, live = _feats(P, s, e); y = P.sp[s:e]
        pick = np.stack([_draw(P.hash, P.dates[k].toordinal()) < frac for k in range(s, e)])
        m = (live & P.ok[s:e])[..., None] & np.isfinite(y) & pick; XX.append(X[m]); Y.append(y[m])
    X = np.concatenate(XX); y = np.clip(np.concatenate(Y), -clip, clip); mod = lgb.train(par, lgb.Dataset(X, y / np.clip(X[:, V360], 1, 50)), 300)
    out = np.full((b - a,) + P.sp.shape[1:], np.nan, "float32")
    for s in range(a, b, 60):
        e = min(b, s + 60); X, live = _feats(P, s, e); live = live & P.ok[s:e]; q = mod.predict(X.reshape(-1, X.shape[-1]), num_threads=1).reshape(X.shape[:3]) * np.clip(X[..., V360], 1, 50)
        q[~live] = np.nan; out[s - a:e - a] = q
    return out


