"""Leak and repeatability test of the frozen version. 1: everything not yet public at the deadline for `day` is scrambled. 2: later files are removed.
Orders on or before `day` must not change. usage: leak.py data_dir day last"""
import sys, copy, numpy as np, pandas as pd, strategy as S
dd, day, last = sys.argv[1:4]; P = S.load(dd, last); y0 = f"{day[:4]}-01-01"; W, i = S.books(P, y0, last); t = P.at(day); n = (P.dates[i] <= day).sum(); rng = np.random.default_rng(0)
Q = copy.copy(P); mix = lambda a: a[:, rng.permutation(a.shape[1])] * 1.7 + 3
for k, first in (("sp", t - S.LAG + 1), ("dac", t), ("dal", t)):
    a = getattr(P, k).copy(); a[first:] = mix(a[first:]); setattr(Q, k, a)
Q.h = dict(sp=Q.sp, dac=Q.dac, dal=Q.dal)
sh = lambda L, first: L[:first] + [(u, x[:, ::-1] * 3 - 50) for u, x in L[first:]]
Q.cda, Q.crt = sh(P.cda, t), sh(P.crt, t - 1); f = P.flag.copy(); f[t - S.WLAG + 1:] = rng.random(f[t - S.WLAG + 1:].shape) < .003; Q.flag = f; Q.ok = ~S.recent(f)
V, _ = S.books(Q, y0, last) if len(sys.argv) < 5 else (W, i); d = np.abs(W - V).sum((1, 2)); print("scrambled: MW changed up to", day, float(d[:n].sum()), "| after", round(float(d[n:].sum())), "of", round(float(np.abs(W[n:]).sum())), flush=True)
R = S.load(dd, day); U, j = S.books(R, y0, day); k = pd.Index(P.nodes).get_indexer(R.nodes); d = np.abs(W[:n][:, k] - U).sum(); print("later files removed: MW changed", float(d), "of", round(float(np.abs(U).sum())), "nodes", len(R.nodes), "of", len(P.nodes), flush=True)
