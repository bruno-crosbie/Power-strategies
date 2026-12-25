"""Test 3: what to do when the strategy is losing. See RULES.md. Needs data/grid_pnl.npz from update.py.
Run: python adaptation/losses.py -> adaptation/results/losses.json"""
import json
from pathlib import Path
import numpy as np
from update import D, E0, L0, END, y, daily, pnl_of, fit, predict, stats, n
ROOT = Path(__file__).resolve().parent
Z = np.load(ROOT / "data/grid_pnl.npz"); P, KEYS, REF = Z["pnl"][:, E0:END], Z["keys"], Z["ref"]
C = L0 - E0; N = P.shape[1]; R = np.random.default_rng(7)


def trail(x, w, f): return np.array([f(x[max(0, t - w):t]) if t >= 20 else np.nan for t in range(len(x))])   # days strictly before t


def scale(x, rule):
    """Size multiplier for each day, using P&L to the day before yesterday's close (one full day of delay)."""
    sd = trail(x, 180, np.std); X = 2 * sd * 30 ** .5; s = np.ones(N)
    if rule == "none": return s
    if rule == "vol":
        v = trail(x, 30, np.std); g = np.divide(sd, v, out=np.ones(N), where=v > 0)
        s = np.where(np.isfinite(g), np.minimum(g, 2), 1); return np.r_[1, s[:-1]]
    if rule == "filter90":
        c = trail(x, 90, np.sum); s = np.where(np.isfinite(c) & (c <= 0), 0.0, 1.0); return np.r_[1, s[:-1]]
    cum = peak = 0.0; off = 0; state = "on"; paper = np.r_[0, np.cumsum(x)]
    for t in range(N - 1):
        cum += s[t] * x[t]; peak = max(peak, cum); dd = peak - cum; lim = X[t] if np.isfinite(X[t]) and X[t] > 0 else np.inf
        nxt = 1.0
        if rule == "halve":
            pc = paper[: t + 2]; d = pc.max() - pc[-1]; nxt = .25 if d > 2 * lim else .5 if d > lim else 1.0   # on paper P&L
        elif rule == "kill": nxt = 0.0 if state == "off" or dd > 2 * lim else 1.0; state = "off" if nxt == 0 else "on"
        elif rule == "stop30":
            if state == "off":
                off -= 1; nxt = 0.0
                if off <= 0: state, peak, nxt = "on", cum, 1.0
            elif dd > lim: state, off, nxt = "off", 30, 0.0
        elif rule == "paper":
            if state == "off":
                nxt = 0.0
                if paper[t + 1] - paper[max(0, t - 29)] > 0: state, peak, nxt = "on", cum, 1.0
            elif dd > lim: state, nxt = "off", 0.0
        s[t + 1] = nxt
    return np.r_[1, s[:-1]]                                       # act one day later


def sh(x): return x.mean() / x.std(ddof=1) * 365 ** .5 if x.std() > 0 else 0.0
def mdd(x): c = np.r_[0, np.cumsum(x)]; return (np.maximum.accumulate(c) - c).max()


NAMES = dict(none="Do nothing", stop30="Stop for 30 days", paper="Stop until paper trading recovers", halve="Halve, then quarter", vol="Constant risk", filter90="Trade only if last 90 days made money", kill="Stop for good")
out = dict(rules=[], single=[])
for rule in NAMES:
    row = dict(rule=rule, name=NAMES[rule])
    S = np.array([scale(x, rule) for x in P])
    for per, sl in [("early", slice(0, C)), ("later", slice(C, N))]:
        a = P[:, sl]; q = S[:, sl]; b = a * q
        shifts = R.integers(30, a.shape[1] - 30, 200)
        pl = np.array([[sh(x * np.roll(k, u)) for x, k in zip(a, q)] for u in shifts])
        pp = np.array([[(x * np.roll(k, u)).sum() for x, k in zip(a, q)] for u in shifts])
        row[per] = dict(sharpe=round(np.mean([sh(x) for x in b]), 2), placebo_sharpe=round(pl.mean(), 2), placebo_pct=round(100 * float((pl.mean(1) < np.mean([sh(x) for x in b])).mean())),
                        pnl=round(b.sum(1).mean()), placebo_pnl=round(pp.mean()), dd=round(np.mean([mdd(x) for x in b])), size=round(100 * float(q.mean())),
                        better=int(sum(sh(x) > sh(w) for x, w in zip(b, a))))
    out["rules"].append(row); print(row)

# Is a bad month followed by another? (all grid strategies with at least a 30-day window refitted at most every 90 days)
M = P[:, : N // 30 * 30].reshape(len(P), -1, 30).sum(2); mc = C // 30
f = lambda A: float(np.mean([np.corrcoef(a[:-1], a[1:])[0, 1] for a in A if a.std() > 0]))
out["month_autocorr"] = dict(early=round(f(M[:, :mc]), 2), later=round(f(M[:, mc:]), 2))

# Refit only when it hurts (added after the rules were fixed): 365-day ridge, refit on a drawdown of X, else left frozen
pred = np.full(n, np.nan); m = fit(E0, 365); hist = np.zeros(D.D); peak = cum = 0.0; k = 0
for d in range(E0, END):
    a, e = D.row0[d], D.row0[d + 1]; pred[a:e] = predict(m, a, e); q = np.full(n, np.nan); q[a:e] = pred[a:e]
    hist[d] = pnl_of(q)[0][a:e].sum(); cum += hist[d]; peak = max(peak, cum)
    if d - E0 > 30 and peak - cum > 2 * hist[max(E0, d - 180):d + 1].std() * 30 ** .5: m = fit(d + 1, 365); peak = cum; k += 1
out["event_refit"] = dict(refits=k, early=stats(pred, E0, L0), later=stats(pred, L0, END)); print(out["event_refit"])

# How often a working strategy loses, and how long a dead one takes to notice. 20-day block bootstrap of real daily P&L.
x = daily(pnl_of(REF)[0])[E0:END]; later = x[C:]
okr = D.ok & np.isfinite(REF); skill = daily(np.where(okr, np.nan_to_num(REF) * np.nan_to_num(y), 0))[E0:END][C:]
def boot(z, days, m): 
    s = R.integers(0, len(z) - 20, (m, days // 20 + 1)); return np.concatenate([z[s[:, i, None] + np.arange(20)] for i in range(s.shape[1])], 1)[:, :days]
z = (later - later.mean()) / later.std(); res = []
for S in (1, 1.5, 2, 3, 5):
    B = boot(z, 1095, 4000) + S / 365 ** .5; cs = B.cumsum(1); c0 = np.concatenate([np.zeros((4000, 1)), cs], 1); y1 = c0[:, :366]
    dd = (np.maximum.accumulate(y1, 1) - y1).max(1); pk = np.maximum.accumulate(c0, 1); under = c0 < pk; run = np.zeros(4000); best = np.zeros(4000)
    for t in range(c0.shape[1]): run = np.where(under[:, t], run + 1, 0); best = np.maximum(best, run)
    res.append(dict(sharpe=S, lose={h: round(100 * float((cs[:, h - 1] < 0).mean()), 1) for h in (30, 90, 180, 365)}, dd_med=round(float(np.median(dd) / S / 365 ** .5 * 12), 1), dd95=round(float(np.quantile(dd, .95) / S / 365 ** .5 * 12), 1), under_med=round(float(np.median(best) / 30.4), 1)))
out["normal"] = res; print(*res, sep="\n")

def detect(z, label, years=8, m=2000):
    """CUSUM on daily scores, set so a working strategy is wrongly stopped in 10% of years."""
    z = z / z.std(); mu = z.mean(); A = boot(z, 365 * years, m)
    def cus(B):
        g = np.zeros(m); top = np.zeros_like(B)
        for t in range(B.shape[1]): g = np.maximum(0, g + mu / 2 - B[:, t]); top[:, t] = g
        return np.maximum.accumulate(top, 1)
    h = np.quantile(cus(A)[:, 364], .9); dead = cus(A - mu)
    t = np.where((dead > h).any(1), (dead > h).argmax(1), 365 * years); r = dict(score=label, annual_sharpe=round(float(mu * 365 ** .5), 2), median_months=round(float(np.median(t) / 30.4), 1), p90_months=round(float(np.quantile(t, .9) / 30.4), 1)); print(r); return r
out["detect"] = [detect(later, "Daily P&L"), detect(skill, "Forecast x outcome, every half-hour")]

json.dump(out, open(ROOT / "results/losses.json", "w"), indent=1); print(out["month_autocorr"])
