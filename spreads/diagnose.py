"""Descriptive checks on rule A, made after the unseen score. Not a second test. Writes results/diagnose.json."""
import json

import numpy as np
import pandas as pd

import crack as k
from common import score, tstat

out = {}
px, ch, roll, slope = k.load()
R = k.rules(px, ch, slope)
net = lambda parts, span, r=roll, c=ch: (lambda g, x: g - x)(*k.pnl(parts, c, r, span))
a, i = R["A"]["250d buy only"], R["I"]["always long"]
for nm, span in (("training", k.TRAIN), ("unseen", k.TEST)):
    x, y = net(i, span), net(a, span)
    b = np.cov(x, y)[0, 1] / x.var()
    alpha = y - b * x
    pos = a[0][1].shift(1)[span[0]:span[1]]
    out[f"A against always long, {nm}"] = dict(beta=round(b, 2), extra_per_year=round(alpha.mean() * 252, 4), extra_t=round(tstat(alpha), 2),
                                               days_invested=round(float((pos > 0).mean()), 2), yearly_vol=round(y.std() * 252 ** .5, 3), yearly_return=round(y.mean() * 252, 4),
                                               max_drawdown=round(float((y.cumsum() - y.cumsum().cummax()).min()), 3))
# the other half: short when above average
c = k.crack(px, k.W321)
z = lambda n: ((c - c.rolling(n).mean()) / c.rolling(n).std() / 2).clip(-1, 1)
out["unseen t, other versions of A"] = {v: round(tstat(net(p, k.TEST)), 2) for v, p in R["A"].items()}
out["unseen t by averaging window, buy only"] = {n: round(tstat(net([(k.W321, (-z(n)).clip(lower=0))], k.TEST)), 2) for n in (125, 180, 250, 320, 400, 500)}
out["unseen t by delay in trading days"] = {n: round(tstat(net([(k.W321, a[0][1].shift(n))], k.TEST)), 2) for n in (0, 5, 10, 20)}
for nm, w in (("petrol only", k.WGAS), ("diesel only", k.WDIS)):
    s = k.crack(px, w)
    q = (-((s - s.rolling(250).mean()) / s.rolling(250).std() / 2).clip(-1, 1)).clip(lower=0)
    out[f"unseen t, {nm}"] = round(tstat(net([(w, q)], k.TEST)), 2)
y = net(a, k.TEST)
out["A unseen by year"] = {int(n): round(float(v), 3) for n, v in y.groupby(y.index.year).sum().items()}
# spot prices to December 2026: profit ignores the futures curve, so 2013-2024 shows how close spot is to futures
sp = pd.concat({"CL": k.eia("RWTCd"), "RB": k.eia("EER_EPMRU_PF4_Y35NY_DPGd") * 42, "HO": k.eia("EER_EPD2DXL0_PF4_Y35NY_DPGd") * 42}, axis=1, sort=True).dropna()
sc = sp.diff().fillna(0)
s = k.crack(sp, k.W321)
q = (-((s - s.rolling(250).mean()) / s.rolling(250).std() / 2).clip(-1, 1)).clip(lower=0)
ps = lambda sig, span: (lambda g, x: g - x)(*k.pnl([(k.W321, sig)], sc, pd.DataFrame({c: (sc.index.month != np.roll(sc.index.month, 1)).astype(float) for c in k.COST}, sc.index), span))
for nm, sig in (("A", q), ("always long", s * 0 + 1)):
    o = ps(sig, k.TEST)
    f = net(a if nm == "A" else i, k.TEST)
    j = pd.concat([o, f], axis=1, sort=True).dropna().resample("W").sum()
    n = ps(sig, ("2024-04-08", "2026-12-31"))
    out[f"spot prices, {nm}"] = {"weekly correlation with futures profit 2013-24": round(j.corr().iloc[0, 1], 2),
                                "spot t 2013-24": round(tstat(o), 2), "spot return a year 2013-24": round(o.mean() * 252, 3),
                                "Apr 2024 to Dec 2026: t": round(tstat(n), 2), "Apr 2024 to Dec 2026: total": round(n.sum(), 3)}
out["spot 3-2-1 crack, $/bbl, yearly average"] = {int(n): round(float(v), 1) for n, v in s["2019":].groupby(s["2019":].index.year).mean().items()}
json.dump(out, open("results/diagnose.json", "w"), indent=1, default=float)
print(json.dumps(out, indent=1, default=float))
