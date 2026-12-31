"""Test 5: thirteen ways of adapting the same strategy, one change at a time. See RULES.md.
Run: python adaptation/ways.py [price] -> adaptation/results/ways.json, ways_price.json
"price" repeats the forecast methods on the market price itself (MID), added after the first results."""
import json, sys
import numpy as np, pandas as pd
import update
from update import D, E0, L0, END, ALPHA, y, n, ROOT, FEATS, fit, predict, pnl_of, daily, stats

PRICE = len(sys.argv) > 1; DRIFT = .1
if PRICE:
    mid = pd.read_parquet(ROOT.parent / "rolling/data/dataset.parquet").mid.ffill(); spread_sd = np.nanstd(y)
    D.X = np.column_stack([D.X, mid.shift(5), mid.shift(48)]); D.ok = np.isfinite(D.X).all(1); y = update.y = mid.clip(-500, 500).to_numpy()
    DRIFT *= y.std() / spread_sd                                 # same drift relative to the size of the target
DAYS = range(E0, END); WK = 7; M = D.X.shape[1] + 1


def weekly(f):                                                  # f(day) -> model; refit weekly
    p = np.full(n, np.nan)
    for d in range(E0, END, WK): a, e = D.row0[d], D.row0[min(END, d + WK)]; p[a:e] = predict(f(d), a, e)
    return p


def wfit(d, w, target=None):
    """Weighted ridge. w: weight for each day before d - 1."""
    t = y if target is None else target; e = D.row0[d - 1]; ix = np.arange(e); W = w[D.day[:e]]; k = D.ok[:e] & (W > 1e-6) & np.isfinite(t[:e]); ix, W = ix[k], W[k]; W = W / W.sum(); X = D.X[ix]
    mu = W @ X; sd = np.sqrt(W @ (X - mu) ** 2) + 1e-9; Z = np.clip((X - mu) / sd, -3, 3); zm = W @ Z; ym = W @ t[ix]; Zc = Z - zm
    return mu, sd, zm, ym, np.linalg.solve((Zc * W[:, None]).T @ Zc + ALPHA * np.eye(Z.shape[1]), (Zc * W[:, None]).T @ (t[ix] - ym))


def dsum(v): return np.bincount(D.day, np.where(D.ok, np.nan_to_num(v), 0), D.D)
def roll(v, w, f=np.mean): return np.array([f(v[max(0, d - 1 - w):d - 1]) if d > 10 else np.nan for d in range(D.D)])   # days to d - 2: one full day of gap


base = weekly(lambda d: fit(d, 365)); P = {"base": base}
P["all"] = weekly(lambda d: fit(d, 9999))
P["fade"] = weekly(lambda d: wfit(d, .5 ** ((d - 2 - np.arange(d - 1)) / 90)))
P["average"] = np.mean([weekly(lambda d, w=w: fit(d, w)) for w in (56, 84, 112, 714, 721, 728)], 0)

# similar days: describe each day by what is known before it starts (day-ahead-like: yesterday's values), pick the 180 nearest
raw = pd.read_parquet(ROOT.parent / "rolling/data/dataset.parquet"); cnt = np.maximum(1, dsum(np.ones(n)))
desc = np.column_stack([dsum(D.X[:, FEATS.index(f)]) / cnt for f in ("wind_fc", "demand_fc", "niv_mean_24h")] + [dsum(raw.mid.to_numpy()) / cnt])
def similar(d):
    H = desc[:d - 1]; q = desc[d - 2]; sd = H.std(0); s = (((H - q) / sd) ** 2).sum(1); w = np.zeros(d - 1); w[np.argsort(s)[:180]] = 1; return wfit(d, w)
P["similar"] = weekly(similar)

# Kalman filter on the 13 weights and the intercept, inputs standardised by the first model
mu, sd, zm, ym, b = fit(E0, 365); Z = np.column_stack([np.ones(n), np.clip((np.nan_to_num(D.X) - mu) / sd, -3, 3) - zm]); th = np.r_[ym, b]; C = np.eye(M) * (DRIFT * 10) ** 2; p = np.full(n, np.nan); s2 = np.nanvar(y[D.row0[E0 - 180]:D.row0[E0 - 1]])
for d in DAYS:
    a, e = D.row0[d], D.row0[d + 1]; p[a:e] = Z[a:e] @ th
    q = np.arange(D.row0[d - 1], D.row0[d]); q = q[D.ok[q]]          # learnt after day d is traded, so day d - 1 first counts on day d + 1
    C += np.eye(M) * DRIFT ** 2; H = Z[q]; S = H @ C @ H.T + s2 * np.eye(len(q)); G = np.linalg.solve(S, H @ C).T; r = y[q] - H @ th; th = th + G @ r; C = C - G @ H @ C; s2 = .97 * s2 + .03 * (r ** 2).mean()
P["kalman"] = p


def correct(f):
    """Regress outcome on forecast over 28 days, shrink half-way to 'no change'."""
    xy, xx, sx, sy = dsum(f * y), dsum(f * f), dsum(f), dsum(y); o = np.full(n, np.nan)
    for d in DAYS:
        a, e = D.row0[d], D.row0[d + 1]; w = slice(max(E0, d - 29), d - 1); N = cnt[w].sum() if d - E0 > 20 else 0
        if N: mx, my = sx[w].sum() / N, sy[w].sum() / N; v = xx[w].sum() / N - mx * mx; k = (xy[w].sum() / N - mx * my) / max(v, 1e-6); k = np.clip(.5 + .5 * k, 0, 2); o[a:e] = f[a:e] * k + .5 * (my - mx) + (1 - k) * mx
        else: o[a:e] = f[a:e]
    return o
P["bias"] = correct(base)

err = dsum((y - np.nan_to_num(base)) ** 2) / cnt; err[:E0] = np.nan; mem = np.full(D.D, 365); alarm = 0
for d in DAYS:
    h = err[max(E0, d - 366):d - 1]
    if len(h) > 80 and d - alarm > 60 and h[-20:].mean() > h.mean() + 2 * h.std() / 20 ** .5: alarm = d
    if alarm: mem[d] = min(365, 60 + d - alarm)
P["alarm"] = weekly(lambda d: fit(d, int(mem[d]))); n_alarm = int((np.diff(mem) < 0).sum())

WIN = (30, 90, 180, 365, 730, 9999); E = np.array([weekly(lambda d, w=w: fit(d, w)) for w in WIN]); L = np.array([dsum((y - np.nan_to_num(f)) ** 2) / cnt for f in E]); L[:, :E0] = 0
vote, lead = np.full(n, np.nan), np.full(n, np.nan)
for d in DAYS:
    a, e = D.row0[d], D.row0[d + 1]; w = slice(max(E0, d - 61), d - 1)
    if d - E0 < 20: vote[a:e] = lead[a:e] = E[:, a:e].mean(0); continue
    l = L[:, w].sum(1); s = l - l.min(); g = np.exp(-s / (2 * L[3, w].mean() ) * cnt[w].mean() / 10); vote[a:e] = g / g.sum() @ E[:, a:e]; lead[a:e] = E[np.argmin(l), a:e]
P["vote"], P["leader"] = vote, lead

vol = np.sqrt(roll(dsum(y ** 2) / cnt, 30)); hv = vol[D.day]; yn = np.where(np.isfinite(hv), y / hv, np.nan)
P["scaled"] = weekly(lambda d: wfit(d, (np.arange(d - 1) >= d - 366).astype(float), yn)) * hv


def risk(pn):
    s = np.ones(D.D)
    for d in range(E0 + 32, END):
        l, s_ = pn[max(E0, d - 181):d - 1].std(), pn[d - 31:d - 1].std(); s[d] = min(2, l / s_) if s_ > 0 else 1
    return pn * s
PN = {k: daily(pnl_of(v)[0]) for k, v in P.items()}; PN["risk"] = risk(PN["base"])
cand = []
for t in (2, 5, 8, 12):                                            # same rule, other entry points
    m = np.abs(np.nan_to_num(base)); pos = np.where(D.ok & (m >= t), np.sign(np.nan_to_num(base)) * 50 * np.minimum(1, m / 20), 0); cand.append(daily(pos * .5 * np.nan_to_num(D.s) - np.abs(pos) * .5))
cand = np.array(cand); o = np.zeros(D.D); c = 1
for d in DAYS:
    if (d - E0) % 30 == 0 and d - E0 > 60: c = int(np.argmax(cand[:, max(E0, d - 181):d - 1].sum(1)))
    o[d] = cand[c, d]
PN["threshold"] = o
SC = np.mean([weekly(lambda d, w=w: wfit(d, (np.arange(d - 1) >= d - 1 - w).astype(float), yn)) for w in (56, 84, 112, 714, 721, 728)], 0) * hv
P["combined"] = correct(SC); PN["combined"] = risk(daily(pnl_of(P["combined"])[0]))

PER = dict(early=(E0, L0), later=(L0, END)); out = {}; bl = dsum((y - np.nan_to_num(base)) ** 2)
def tt(x): return round(float(x.mean() / (x.std(ddof=1) / len(x) ** .5)), 2) if x.std() > 0 else 0.0
for k, pn in PN.items():
    r = dict()
    for q, (a, e) in PER.items():
        x = pn[a:e]; cum = np.r_[0, np.cumsum(x)]; r[q] = dict(pnl=round(x.sum()), sharpe=round(float(x.mean() / x.std(ddof=1) * 365 ** .5), 2), dd=round(float((np.maximum.accumulate(cum) - cum).max())))
        if k in P: l = dsum((y - np.nan_to_num(P[k])) ** 2); r[q].update(r2=stats(P[k], a, e)["r2"], err=round(100 * float((l[a:e].sum() / bl[a:e].sum()) ** .5 - 1), 2), t=tt((bl - dsum((y - np.nan_to_num(P[k])) ** 2))[a:e]))
    nz = np.concatenate([pn[a:e] / pn[a:e].std() - PN["base"][a:e] / PN["base"][a:e].std() for a, e in PER.values()]); r["t_risk"] = tt(nz)
    if PRICE: [r[q].pop(z) for q in PER for z in ("pnl", "sharpe", "dd")]; r.pop("t_risk")
    if not PRICE or k in P: out[k] = r; print(k, r)
print("alarms", n_alarm); out["alarms"] = n_alarm
json.dump(out, open(ROOT / ("results/ways_price.json" if PRICE else "results/ways.json"), "w"), indent=1)
