"""Choose the six stack settings on development days only (delivery before July 2025)."""
import numpy as np, pandas as pd, sys, time
from quant import base
from stack import *
END = pd.Timestamp('2025-07-01'); T = base(); T = T[T.index < '2025-07-01 05:00']; hh = pd.read_parquet('data/hh.parquet').hh
s = Stack(T, hh, until=END); ok = s.days < END
print('held back', np.nanpercentile(s.held[ok], [5, 25, 50, 75, 95]).round(), 'gap', np.nanpercentile(s.gap[ok], [5, 50, 95]).round())

import sys, json
from concurrent.futures import ProcessPoolExecutor
R = {i: s.fit(D) for i, D in enumerate(s.days)}; R = {i: r for i, r in R.items() if r is not None}
EPS = np.sort(np.random.default_rng(0).standard_t(6, 60))
f = lambda x: np.where(x > 60, 60 + 60 * np.log(np.maximum(x, 60) / 60), x)   # prices above 60 count on a log scale
def crps(e, y):  # e sorted n x m
    m = e.shape[1]; return np.abs(e - y[:, None]).mean(1) - ((2 * np.arange(1, m + 1) - m - 1) * e).sum(1) / m**2
def run(q):
    s.q = q; a, b = [], []
    for i, r in R.items():
        S, add, cap = s.supply(r, s.hhd[i], s.res[i], s.wind_av()[i], s.solar_av()[i], s.days[i].dayofyear)
        a += [clear(S[h].sum(0), s.load[i, h] + add[h] + 1e3 * q['sig'] * EPS) for h in range(24)]; b += list(s.lam[i])
    a, b = np.array(a), np.array(b); k = ~np.isnan(a.sum(1) + b); a, b = a[k], b[k]; md = np.median(a, 1); o = np.argsort(b)
    return dict(q=q, crps=float(crps(f(a), f(b)).mean()), mae=float(np.abs(f(md) - f(b)).mean()), cr_top=float(crps(f(a), f(b))[o[-330:]].mean()), p100=float((a > 100).mean() * len(b)), n100=int((b > 100).sum()), p500=float((a > 500).mean() * len(b)), n500=int((b > 500).sum()), br100=float((((a > 100).mean(1) - (b > 100))**2).mean() / ((b > 100).mean() * (b <= 100).mean())))
if __name__ == '__main__':
    g = np.random.default_rng(1); L = [{**Q0, 'sig': 2.0}] + [dict(sig=g.uniform(.5, 4), gt=g.uniform(.4, 1.3), steam=g.uniform(.2, 1.2), bat=g.uniform(.8, 1.3), held_hi=g.uniform(-7, 2), start=g.uniform(0, 40), span=g.uniform(15, 80)) for _ in range(int(sys.argv[1]))]
    with ProcessPoolExecutor(3) as x: o = sorted(x.map(run, L), key=lambda r: r['crps'])
    for r in o[:6] + [r for r in o if r['q']['gt'] == .8]: print({k: (round(v, 2) if not isinstance(v, dict) else {a: round(b, 2) for a, b in v.items()}) for k, v in r.items()})
