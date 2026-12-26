"""Test 4, 365-day window: infinite-width limit only (17,520 rows, refit every 90 days). Cholesky, one per penalty.
Run: python adaptation/limit365.py -> data/pred_T365_s0.npz"""
import time
import numpy as np, pandas as pd
from scipy.linalg import cho_factor, cho_solve
from overfit import Data, arccos_kernel, CLIP, XCLIP, GAP, START, ROOT

D = Data(); n = len(D.s); LAM = [0.0, 1e-3, 1e-1]; EVERY = 90
first = int((START - D.days[0]) / pd.Timedelta(days=1)); refits = list(range(first, D.D, EVERY))
pred = np.full((3, n), np.nan, np.float32); fitr2 = np.full((3, len(refits)), np.nan); t0 = time.time()
for ri, r in enumerate(refits):
    a, e = D.row0[max(0, r - GAP - 365)], D.row0[r - GAP]; tr = np.arange(a, e)[D.ok[a:e]]
    te = np.arange(D.row0[r], D.row0[min(D.D, r + EVERY)]); te = te[D.ok[te]]
    mu, sd = D.X[tr].mean(0), D.X[tr].std(0) + 1e-9
    f = lambda ix: np.column_stack([np.clip((D.X[ix] - mu) / sd, -XCLIP, XCLIP), np.ones(len(ix))])
    Xa, Xe = f(tr), f(te); y = np.clip(D.s[tr], -CLIP, CLIP); yb = y.mean(); T = len(tr)
    K = np.empty((T, T))
    for i in range(0, T, 1000): K[i:i + 1000] = arccos_kernel(Xa[i:i + 1000], Xa)      # in blocks to stay within memory
    Kt = arccos_kernel(Xe, Xa); m = K.mean(0); g = m.mean()
    K -= m[None]; K -= m[:, None]; K += g; Kt = Kt - Kt.mean(1, keepdims=True) - m[None] + g
    kap = np.trace(K) / T
    for i, lam in enumerate(LAM):
        M = K + kap; M[np.diag_indices(T)] += (lam * T + 1e-11) * kap
        al = cho_solve(cho_factor(M, lower=True, overwrite_a=True, check_finite=False), y - yb, check_finite=False)
        pred[i, te] = yb + Kt @ al; res = y - yb - K @ al; fitr2[i, ri] = 1 - (res ** 2).sum() / ((y - yb) ** 2).sum()
    print(365, ri, round(time.time() - t0), flush=True)
np.savez(ROOT / "data/pred_T365_s0.npz", keys=np.array([(-1, l) for l in LAM]), pred=pred, plac=pred * np.nan, fitr2=fitr2, base=pred[0] * np.nan)
