"""Test 4: from 10 to 1,000,000 (and infinitely many) parameters on GB imbalance data. See RULES.md.

Model: P random ReLU neurons, output weights by least squares. Solved in the T x T dual when P > T, so the cost of
an extra neuron is only the cost of adding it to the kernel; one pass over the neurons gives every P on the way.
The infinite-P limit is the order-1 arc-cosine kernel, evaluated exactly.

Run: python adaptation/overfit.py T_DAYS MAX_P SEED [price]     (MAX_P = 0 -> infinite limit only)
"price" is a comparison added after the first results: the same models forecast the market price itself (MID), which is
far easier to forecast than the gap. Two inputs are added: the last known MID and MID at the same time yesterday.
Writes adaptation/data/pred_T{T}_s{SEED}.npz: walk-forward predictions, not committed.
"""
import sys, time
from pathlib import Path
import numpy as np
from scipy.linalg import cho_factor, cho_solve

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "rolling"))
from engine import Data            # noqa: E402
import pandas as pd                # noqa: E402

PS = [10, 30, 100, 300, 700, 1000, 1440, 2000, 3000, 4320, 6000, 10_000, 30_000, 100_000, 300_000, 1_000_000]
LAMS = [0.0, 1e-4, 1e-3, 1e-2, 1e-1, 1.0]
CLIP, XCLIP, EVERY, GAP = 100.0, 3.0, 30, 1
START = pd.Timestamp("2022-01-01", tz="UTC")


def arccos_kernel(A, B):
    na = np.sqrt((A * A).sum(1)); nb = np.sqrt((B * B).sum(1))
    c = np.clip(A @ B.T / na[:, None] / nb[None], -1, 1)
    th = np.arccos(c)
    return na[:, None] * nb[None] * (np.sin(th) + (np.pi - th) * c) / np.pi


def solve_dual(K, Kt, Y, rank):
    """Centred kernel regression for every penalty.
    K: T x T, Kt: N x T, Y: T x m (centred). Penalties are relative to the mean kernel diagonal.
    rank = number of neurons when that is below T: no penalty is then ordinary least squares."""
    T = len(K)
    r = K.mean(0); g = r.mean()
    Kc = K - r[None] - r[:, None] + g
    Ktc = Kt - Kt.mean(1, keepdims=True) - r[None] + g
    kap = np.trace(Kc) / T
    if rank > T:                                  # full rank: one Cholesky per penalty is about ten times faster
        for lam in LAMS:
            M = Kc + kap                          # adds the constant direction back so M is invertible
            M[np.diag_indices(T)] += lam * T * kap
            a = cho_solve(cho_factor(M, lower=True, overwrite_a=True, check_finite=False), Y, check_finite=False)
            yield lam, Ktc @ a, Kc @ a
        return
    w, V = np.linalg.eigh((Kc + Kc.T) / 2)
    keep = np.zeros(T, bool); keep[T - min(rank, T - 1):] = True; keep &= w > 1e-11 * w[-1]
    w, V = w[keep], V[:, keep]
    c = V.T @ Y; KV = Ktc @ V
    for lam in LAMS:
        q = c / (w + lam * T * kap)[:, None]
        yield lam, KV @ q, V @ (w[:, None] * q)


PS_90 = [10, 100, 1000, 4320, 10_000, 30_000, 100_000]      # thinner list: each step costs 27x more


def price_data(D):
    """Swap the target to MID. The spread series D.s is no longer used for anything in this mode."""
    mid = pd.read_parquet(ROOT.parent / "rolling/data/dataset.parquet").mid.ffill()
    D.X = np.column_stack([D.X, mid.shift(5), mid.shift(48)]); D.s = mid.to_numpy()
    D.ok = np.isfinite(D.X).all(1) & np.isfinite(D.s)
    return D


def main(tdays, maxp, seed, price=False):
    global PS, CLIP
    if price: CLIP = 500.0
    if tdays >= 90: PS = PS_90
    D = price_data(Data()) if price else Data()
    first = int((START - D.days[0]) / pd.Timedelta(days=1))
    refits = list(range(first, D.D, EVERY))
    keys = [(P, l) for P in PS if P <= maxp for l in LAMS] + [(-1, l) for l in LAMS]   # -1 = infinite
    kix = {k: i for i, k in enumerate(keys)}
    n = len(D.s)
    pred = np.full((len(keys), n), np.nan, np.float32)      # true targets
    plac = np.full((len(keys), n), np.nan, np.float32)      # day-shuffled targets
    fitr2 = np.full((len(keys), len(refits)), np.nan)
    base = np.full(n, np.nan, np.float32)
    t0 = time.time()
    for ri, r in enumerate(refits):
        a, e = D.row0[max(0, r - GAP - tdays)], D.row0[r - GAP]
        tr = np.arange(a, e)[D.ok[a:e]]
        te = np.arange(D.row0[r], D.row0[min(D.D, r + EVERY)]); te = te[D.ok[te]]
        mu, sd = D.X[tr].mean(0), D.X[tr].std(0) + 1e-9
        f = lambda ix: np.column_stack([np.clip((D.X[ix] - mu) / sd, -XCLIP, XCLIP), np.ones(len(ix))])
        Xa, Xe = f(tr), f(te)
        y = np.clip(D.s[tr], -CLIP, CLIP); ybar = y.mean(); base[te] = ybar
        days = D.day[tr]; u = np.unique(days); perm = dict(zip(u, np.random.default_rng(r).permutation(u)))
        hh = tr - D.row0[days]
        look = dict(zip(zip(days, hh), y)); ys = np.array([look.get((perm[d], h), ybar) for d, h in zip(days, hh)])
        Y = np.column_stack([y - ybar, ys - ys.mean()])
        T = len(tr)

        def store(P, lam, pe, ptr):
            k = kix[(P, lam)]
            pred[k, te] = ybar + pe[:, 0]; plac[k, te] = ys.mean() + pe[:, 1]
            fitr2[k, ri] = 1 - ((Y[:, 0] - ptr[:, 0]) ** 2).sum() / (Y[:, 0] ** 2).sum()

        X = np.vstack([Xa, Xe]); K = np.zeros((T + len(te), T)); done = 0
        gen = np.random.default_rng(1000 + seed)            # same neurons at every refit
        for P in [p for p in PS if p <= maxp]:
            while done < P:
                m = min(5000, P - done)
                W = gen.standard_normal((m, X.shape[1]))
                dt = np.float64 if done < 20_000 else np.float32
                F = np.maximum(X.astype(dt) @ W.T.astype(dt), 0) * dt(np.sqrt(2))
                K += F @ F[:T].T
                done += m
            for lam, pe, ptr in solve_dual(K[:T] / P, K[T:] / P, Y, P): store(P, lam, pe, ptr)
        Kinf = arccos_kernel(X, Xa)
        for lam, pe, ptr in solve_dual(Kinf[:T], Kinf[T:], Y, T + 1): store(-1, lam, pe, ptr)
        if ri % 10 == 0: print(tdays, seed, ri, len(refits), round(time.time() - t0), flush=True)
    out = ROOT / "data"; out.mkdir(exist_ok=True)
    np.savez(out / f"{'price' if price else 'pred'}_T{tdays}_s{seed}.npz", keys=np.array(keys), pred=pred, plac=plac, fitr2=fitr2, base=base)


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), len(sys.argv) > 4)
