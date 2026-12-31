"""The adaptive forecast. Every fitted number is refitted each day on past days only, with older days counting for less.

  1  site weights     each weather model's site power is turned into GB wind (or solar) with weights >= 0, refitted daily
  2  blend            the operator's forecast and every weather model are combined; weights follow recent performance
     correction       small trees fitted on the blend's past errors, refitted monthly, add what the blend leaves out
  3  expected miss    warning signs (ensemble spread, disagreement, ramp, level, recent misses) give a size of error for each hour
  4  ranges           quantiles of past error / expected miss, by output level, give the range; an online step corrects the coverage
  5  confidence       100 = smallest expected miss of the last year, 0 = largest

Outturn of day D is used from the forecast for day D+2 on (LAG), as it is not complete when the forecast for D+1 is made.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
from scipy.optimize import nnls

LAG = 2
JOBS = int(os.environ.get("JOBS", 4))                                           # threads for the trees
FREEZE = None        # set to a day number to stop all learning after it (used only to measure what the updating is worth)
QS = np.round(np.arange(.05, .96, .05), 2)
SET = dict(site_hl=45, site_lam=5., blend_hl=30, blend_lam=30., solar_hl=30, solar_lam=3., sblend_hl=200, sblend_lam=.3,
           demand_hl=180, demand_lam=5., scale_hl=365, band_win=365, band_hl=200, step=.01, trees=True, rich=False, thin=1)
SET2 = {**SET, "site_hl": 30, "site_lam": 15., "solar_lam": 10., "rich": True, "thin": 4}         # version 2: 99 farms, more inputs to the correction


def _solve(A, b, free_last):
    """Least squares from normal equations with coefficients >= 0; the last one (the constant) may be negative."""
    if free_last:
        A = np.block([[A, -A[:, -1:]], [-A[-1:], A[-1:, -1:]]])
        b = np.r_[b, -b[-1]]
    L = np.linalg.cholesky(A + np.eye(len(b)) * 1e-9 * (1 + np.trace(A) / len(b)))
    w = nnls(L.T, np.linalg.solve(L, b))[0]
    if free_last:
        w[-2] -= w[-1]
        w = w[:-1]
    return w


def site_weights(X, y, ok, hl, lam, start=60):
    """X: day x slot x site. Returns the forecast and the weights used each day."""
    n, h, k = X.shape
    Z = np.concatenate([X, np.ones((n, h, 1), X.dtype)], 2).astype("f8")
    use = ok & np.isfinite(y) & np.isfinite(Z).all(2)
    P, W = np.full((n, h), np.nan), np.full((n, k + 1), np.nan)
    A, b, dec = np.zeros((k + 1, k + 1)), np.zeros(k + 1), .5 ** (1 / hl)
    prior, R, last = np.r_[np.full(k, 1 / k), 0.], np.diag(np.r_[np.full(k, lam), 1e-3]), None
    for d in range(n):
        q = d - LAG
        if q >= 0 and (FREEZE is None or q <= FREEZE):
            A, b = A * dec, b * dec
            if use[q].any():
                z = Z[q, use[q]]
                A, b = A + z.T @ z, b + z.T @ y[q, use[q]]
        if A[-1, -1] > 24 * 25 and d >= start:
            W[d] = _solve(A + R, b + R @ prior, False) if last is None else warm_nnls(A + R, b + R @ prior, last)
            last = W[d]
            P[d] = Z[d] @ W[d]
    return P, W


def warm_nnls(A, b, w):
    """Quadratic problem with weights >= 0, started from the weights in use the day before. Falls back to the full solver."""
    on = w > 0
    for _ in range(30):
        x = np.zeros(len(b))
        if on.any():
            x[on] = np.linalg.solve(A[np.ix_(on, on)], b[on])
        if (x[on] < 0).any():
            on = on & (x > 0)
            continue
        g = b - A @ x
        g[on] = 0
        if g.max() <= 1e-8 * (1 + abs(b).max()):
            return x
        on = on.copy()
        on[g.argmax()] = True
    return _solve(A, b, False)


def solar_weights(X, y, ok, hl, lam, start=40):
    """The same for solar, one fit per hour of day because panels face different ways."""
    n, h, k = X.shape
    P, dec, prior = np.full((n, h), np.nan), .5 ** (1 / hl), np.full(k, .85 / k)
    for s in range(h):
        A, b, x = np.zeros((k, k)), np.zeros(k), np.nan_to_num(X[:, s]).astype("f8")
        good = np.isfinite(X[:, s]).all(1)
        use = ok[:, s] & np.isfinite(y[:, s]) & good
        for d in range(n):
            q = d - LAG
            if q >= 0 and (FREEZE is None or q <= FREEZE):
                A, b = A * dec, b * dec
                if use[q]:
                    A, b = A + np.outer(x[q], x[q]), b + x[q] * y[q, s]
            if d >= start and good[d]:
                P[d, s] = max(0., x[d] @ np.linalg.solve(A + np.eye(k) * lam * .1, b + lam * .1 * prior))
    return P


def blend(E, y, ok, hl, lam, start=60):
    """E: day x slot x forecaster. A forecaster missing for a day is left out and its share goes to the others."""
    n, h, k = E.shape
    here = np.stack([np.isfinite(np.where(ok, E[..., j], 0)).all(1) for j in range(k)], 1)
    Z = np.concatenate([np.nan_to_num(E), np.ones((n, h, 1))], 2)
    P, W = np.full((n, h), np.nan), np.full((n, k + 1), np.nan)
    A, b, dec, seen = np.zeros((k + 1, k + 1)), np.zeros(k + 1), .5 ** (1 / hl), np.zeros(k)
    for d in range(n):
        q = d - LAG
        if q >= 0 and (FREEZE is None or q <= FREEZE):
            A, b, seen = A * dec, b * dec, seen * dec + here[q]
            g = ok[q] & np.isfinite(y[q])
            if g.any() and here[q].any():
                z = Z[q, g].copy()
                z[:, :-1][:, ~here[q]] = z[:, :-1][:, here[q]].mean(1, keepdims=True)
                A, b = A + z.T @ z, b + z.T @ y[q, g]
        a = here[d] & (seen > 10)
        if d >= start and a.any():
            u = np.r_[a, True]
            m = a.sum()
            R = np.diag(np.r_[np.full(m, lam), 4 * lam])
            W[d, u] = _solve(A[np.ix_(u, u)] + R, b[u] + R @ np.r_[np.full(m, 1 / m), 0.], True)
            P[d] = Z[d][:, u] @ W[d, u]
    P[~ok] = np.nan
    return P, W


def ridge(F, y, ok, hl, lam, start=90):
    """Decaying ridge on standardised inputs; a missing input counts as no effect."""
    n, h, k = F.shape
    sd = np.nanstd(F[:400].reshape(-1, k), 0) + 1e-9
    X = np.concatenate([np.nan_to_num(F) / sd, np.ones((n, h, 1))], 2)
    use = ok & np.isfinite(y)
    P, A, b, dec = np.full((n, h), np.nan), np.zeros((k + 1, k + 1)), np.zeros(k + 1), .5 ** (1 / hl)
    for d in range(n):
        q = d - LAG
        if q >= 0 and (FREEZE is None or q <= FREEZE):
            A, b = A * dec, b * dec
            if use[q].any():
                z = X[q, use[q]]
                A, b = A + z.T @ z, b + z.T @ y[q, use[q]]
        if d >= start and A[-1, -1] > 500:
            P[d] = X[d] @ np.linalg.solve(A + np.eye(k + 1) * lam * 24, b)
    return P


def trees(p, y, ok, X, days, start=300):
    """What the linear blend leaves out: small gradient-boosted trees fitted on its past errors, refitted each month."""
    from lightgbm import LGBMRegressor
    e, out = y - p, np.full(p.shape, np.nan)
    good, x = ok & np.isfinite(e), np.stack(np.broadcast_arrays(*X), 2)
    for m in pd.date_range(days[0].replace(day=1), days[-1], freq="MS"):
        old = (days < m - pd.Timedelta(days=LAG - 1))[:, None] & good
        if FREEZE is not None:
            old[FREEZE + 1:] = False
        now = ((days >= m) & (days < m + pd.offsets.MonthBegin(1)))[:, None] & ok & np.isfinite(p)
        if old.any(1).sum() < start or not now.any():
            continue
        f = LGBMRegressor(n_estimators=150, learning_rate=.03, num_leaves=8, min_child_samples=300, subsample=.5, subsample_freq=1,
                          colsample_bytree=.5, objective="l1", verbose=-1, n_jobs=JOBS, random_state=0).fit(x[old], e[old])
        out[now] = p[now] + f.predict(x[now])
    return np.where(np.isfinite(out), out, p)


def ramp(p):
    """Size of the hourly change. One-sided in the first and last hour of the day, where a neighbour is missing."""
    d = np.abs(np.diff(p, axis=1))
    gap = np.full((len(p), 1), np.nan)
    before, after = np.concatenate([gap, d], 1), np.concatenate([d, gap], 1)
    return np.where(np.isfinite(g := np.abs(np.gradient(p, axis=1))), g, np.fmax(before, after))


def expected_miss(F, miss, ok, hl, start=120):
    """Expected absolute error as a mix, with weights >= 0, of warning signs. F: day x slot x sign."""
    n, h, k = F.shape
    Z = np.concatenate([F, np.ones((n, h, 1))], 2)
    use = ok & np.isfinite(miss) & np.isfinite(F).all(2)
    S, W = np.full((n, h), np.nan), np.full((n, k + 1), np.nan)
    A, b, dec = np.zeros((k + 1, k + 1)), np.zeros(k + 1), .5 ** (1 / hl)
    for d in range(n):
        q = d - LAG
        if q >= 0 and (FREEZE is None or q <= FREEZE):
            A, b = A * dec, b * dec
            if use[q].any():
                z = Z[q, use[q]]
                A, b = A + z.T @ z, b + z.T @ miss[q, use[q]]
        if d >= start and A[-1, -1] > 24 * 40:
            sd = np.sqrt(np.diag(A) / A[-1, -1]) + 1e-9
            w = _solve(A / np.outer(sd, sd) / A[-1, -1] + np.eye(k + 1) * 5e-4, b / sd / A[-1, -1], False) / sd
            S[d], W[d] = Z[d] @ w, w
    return S, W


def _wq(x, w, qs):
    o = np.argsort(x)
    c = np.cumsum(w[o])
    return np.interp(np.asarray(qs) * c[-1], c - w[o] / 2, x[o])


def ranges(err, S, level, ok, win, hl, step, shrink=300, start=200):
    """Quantiles of err / S over past days, separately by output level, then widened or narrowed online so that the
    80% range keeps covering 80% (step 0 switches that off)."""
    n, h = err.shape
    r, Q, stretch = err / S, np.full((n, h, len(QS)), np.nan), np.full(n, np.nan)
    use, f, lo, hi = ok & np.isfinite(r), 0., int(np.argmin(abs(QS - .1))), int(np.argmin(abs(QS - .9)))
    for d in range(n):
        q = d - LAG
        if q >= 0 and (FREEZE is None or q <= FREEZE) and np.isfinite(Q[q]).any():
            g = use[q] & np.isfinite(Q[q]).all(1)
            if g.any():
                f = np.clip(f + step * (.8 - ((err[q, g] >= Q[q, g, lo]) & (err[q, g] <= Q[q, g, hi])).mean()), -.4, .6)
        q = q if FREEZE is None else min(q, FREEZE)
        a, b = max(0, q - win + 1), q + 1
        if b < 40 or use[a:b].sum() < 24 * 35:
            continue
        w = (.5 ** ((b - 1 - np.arange(a, b)) / hl))[:, None] * np.ones((1, h))
        x, m, v = r[a:b], use[a:b], level[a:b]
        q0 = _wq(x[m], w[m], QS)
        for k in np.unique(level[d]):
            s, mk = level[d] == k, m & (v == k)
            c = mk.sum() / (mk.sum() + shrink)
            qk = _wq(x[mk], w[mk], QS) if mk.sum() > 50 else q0
            Q[d, s] = (c * qk + (1 - c) * q0)[None] * S[d, s][:, None] * (1 + f)
        stretch[d] = 1 + f
    return Q, stretch


def confidence(S, ok, win=365):
    """Share of the last year's hours with a larger expected miss, 0 to 100."""
    C = np.full(S.shape, np.nan)
    for d in range(60, len(S)):
        x = S[max(0, d - win):d][ok[max(0, d - win):d]]
        x = np.sort(x[np.isfinite(x)])
        if len(x) > 1000:
            C[d] = 100 * (1 - np.searchsorted(x, S[d]) / len(x))
    C[~np.isfinite(S)] = np.nan
    return C


def recent(err, ok, days=10):
    m = pd.DataFrame(np.where(ok, np.abs(err), np.nan)).mean(axis=1)
    return np.repeat(m.rolling(days, min_periods=4).mean().shift(LAG).bfill().values[:, None], err.shape[1], 1)


def back(x, k):
    out = np.full_like(x, np.nan)
    out[k:] = x[:-k]
    return out


def weather_cos(days):
    from weather import cos_zenith, slots
    idx, ok = slots(days)
    return cos_zenith(idx.tz_localize(None).values + np.timedelta64(30, "m"), 52., -1.5).reshape(ok.shape)


def shift(x, k):
    """The value k hours earlier in the day (later if k < 0), held at the ends."""
    if k > 0:
        return np.concatenate([np.repeat(x[:, :1], k, 1), x[:, :-k]], 1)
    return np.concatenate([x[:, -k:], np.repeat(x[:, -1:], -k, 1)], 1)


# ---------------------------------------------------------------- the whole chain for one issue time
def run(days, ok, col, feats, issue, s=SET, full=True):
    """col(name) gives a day x slot array from the hourly table; feats maps a weather model to its features. Returns a dict per target."""
    out, k = {}, issue
    slot, one = np.arange(26)[None] * np.ones((len(days), 1)), np.ones((1, 26))
    season, dow = days.dayofyear.values[:, None] * one, days.dayofweek.values[:, None] * one
    day_miss = lambda e, a=2: np.repeat(np.nanmean(np.where(ok, back(e, a), np.nan), 1)[:, None], 26, 1)
    cap, scap = col("wind_cap"), col("solar_cap")

    # wind, as a share of capacity
    y, op = col("wind") / cap, col(f"wind_op_{k}") / cap
    E, spread, W = [op], [], {}
    for m, f in feats.items():
        p, w = site_weights(np.nanmean(f["pw"], 1) if f["pw"].shape[1] > 1 else f["pw"][:, 0], y, ok, s["site_hl"], s["site_lam"])
        E.append(p); W[m] = w
        if f["pw"].shape[1] > 1:
            spread.append(np.einsum("dmhs,ds->dmh", f["pw"], np.nan_to_num(w[:, :-1]), optimize=True).std(1))
    E = np.stack(E, 2)
    p, w = blend(E, y, ok, s["blend_hl"], s["blend_lam"])
    linear = p
    if s["trees"]:
        far = np.nanmean(feats["ens"]["pw"], 1) if "ens" in feats else np.zeros((len(days), 26, 1))
        X = [p, *np.moveaxis(E, 2, 0), day_miss(y - p), slot, season, np.gradient(p, axis=1)]
        if s["rich"]:
            lead = E[..., 1 + list(feats).index("ens")] if "ens" in feats else p
            X += [shift(p, 2), shift(p, -2), np.nanmax(np.where(ok, p, np.nan), 1)[:, None] * one, day_miss(y - p, 3), day_miss(y - p, 7), day_miss(y - E[..., 0]), np.nanstd(E, 2),
                  *[E[..., j] - p for j in range(E.shape[2])], *[shift(lead, j) - lead for j in (1, -1, 3, -3)]]
        p = trees(p, y, ok, X + list(np.moveaxis(far[..., :: s["thin"]], 2, 0)), days)
    p = np.clip(p, 0, 1.1 if s["rich"] else 1)                                      # the published capacity can be behind the real one
    gap = np.nanstd(E, 2)
    signs = [np.nanmean(np.stack(spread, 2), 2), gap, ramp(p), np.clip(p * (1 - p), 0, None), recent(y - p, ok)]
    out["wind"] = dict(y=y * cap, op=op * cap, p=p * cap, unit=cap, signs=signs, level=np.digitize(p, [.15, .35, .6]), experts=E * cap[..., None],
                       names=["operator", *feats], weights=w, sites=W, floor=0., linear=linear * cap)
    if full:
        # solar, as a share of capacity
        y, op_mw = col("solar") / scap, col(f"solar_op_{k}")
        ops = op_mw / col(f"solar_op_cap_{k}")                                      # operator, put on the current capacity
        sun = ok & (np.nan_to_num(ops) > .002)
        E, sd = [np.where(ok, ops, np.nan)], []
        for m, f in feats.items():
            E.append(solar_weights(f["rad"], y, ok, s["solar_hl"], s["solar_lam"]))
            if f["pw"].shape[1] > 1:
                sd.append(f["rad_sd"].mean(2))
        E = np.stack(E, 2)
        p, w = blend(E, y, sun, s["sblend_hl"], s["sblend_lam"])
        T = np.nanmean(np.stack([f["temp"].mean(2) for f in feats.values()], 2), 2)
        if s["trees"]:
            main = feats.get("ens", next(iter(feats.values())))
            high = weather_cos(days)
            X = [p, *np.moveaxis(E, 2, 0), day_miss(np.where(sun, y - p, np.nan)), slot, season, T, high, *np.moveaxis(main["rad"][..., :: s["thin"]], 2, 0), main["rad_sd"].mean(2)]
            p = trees(p, y, sun, X, days)
        p = np.where(sun, np.clip(p, 0, 1), np.where(np.isfinite(ops) & ok, 0., np.nan))
        out["solar"] = dict(y=y * scap, op=op_mw, p=p * scap, unit=scap, experts=E * scap[..., None], names=["operator", *feats], weights=w, floor=0., sun=sun,
                            signs=[np.nanmean(np.stack(sd, 2), 2), np.nanstd(E, 2), np.nan_to_num(p), np.clip(p * (.7 - p), 0, None), recent(np.where(sun, y - p, np.nan), ok)],
                            level=np.digitize(np.nan_to_num(p), [.05, .2, .4]))
        # demand, as a correction to the operator
        y, op = col("demand"), col(f"demand_op_{k}")
        e, sol = y - op, out["solar"]["p"]
        h, cold = (slot - 1) * 2 * np.pi / 24, np.clip(15.5 - T, 0, None)
        F = [op_mw - sol, sol, cold, cold - back(cold, 1), back(e, 2), back(e, 7), day_miss(e), (dow >= 5) * 1., np.sin(h), np.cos(h), np.sin(2 * h), np.cos(2 * h)]
        p = op + ridge(np.stack(F, 2), e, ok, s["demand_hl"], s["demand_lam"])
        if s["trees"]:
            X = [op_mw - sol, sol, T, cold - back(cold, 1), back(e, 2), back(e, 7), day_miss(e), day_miss(e, 3), dow, slot, season, op,
                 col(f"wind_op_{k}"), back(op, 1) - op, scap - col(f"solar_op_cap_{k}")]
            p = trees(p, y, ok, X, days)
        su = out["solar"]
        out["demand"] = dict(y=y, op=op, p=p, unit=30000., floor=0., level=np.digitize(np.nan_to_num(su["p"] / scap), [.02, .2]),
                             signs=[su["signs"][0] * scap / 30000, su["signs"][1] * scap / 30000, ramp(p) / 30000, recent((y - p) / 30000, ok)])
        # residual demand: what other plant must supply
        a, b = out["demand"], out["wind"]
        out["residual"] = dict(y=a["y"] - b["y"], op=a["op"] - b["op"], p=a["p"] - b["p"], unit=30000., floor=None, level=b["level"],
                               signs=[x * cap / 30000 for x in b["signs"][:4]] + a["signs"][:3] + [recent((a["y"] - b["y"] - a["p"] + b["p"]) / 30000, ok)])
    for name, o in out.items():
        u = o["unit"]
        err, good = (o["y"] - o["p"]) / u, o.get("sun", ok)
        S, o["sign_weights"] = expected_miss(np.stack(o["signs"], 2), np.abs(err), good, s["scale_hl"])
        S = np.clip(S, .003, None)
        Q, o["stretch"] = ranges(err, S, o["level"], good, s["band_win"], s["band_hl"], s["step"])
        q = o["p"][..., None] + Q * (u[..., None] if np.ndim(u) else u)
        if o["floor"] is not None:
            q = np.clip(q, o["floor"], (1.1 if s["rich"] and name == "wind" else 1) * u[..., None] if np.ndim(u) else None)
        if name == "solar":
            q = np.where((ok & ~good & np.isfinite(o["p"]))[..., None], 0., q)
        o["q"], o["miss"], o["conf"] = q, S * u, confidence(np.where(good, S, np.nan), good)
    return out


def chance_below(x, q):
    """Probability that outturn is below x, read from the forecast quantiles with straight tails."""
    qs = np.r_[0., QS, 1.]
    lo, hi = q[..., :1] - 1.0 * (q[..., 3:4] - q[..., :1]), q[..., -1:] + 1.0 * (q[..., -1:] - q[..., -4:-3])
    g = np.concatenate([lo, q, hi], -1) + np.arange(len(qs)) * 1e-6
    out = np.full(x.shape, np.nan)
    for i in np.ndindex(x.shape):
        if np.isfinite(x[i]) and np.isfinite(g[i]).all():
            out[i] = np.interp(x[i], g[i], qs)
    return out
