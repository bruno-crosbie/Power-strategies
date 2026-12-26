"""Batched copy of the first-phase congestion-neutral rule (../../newyork/strategy.py), so that many variants share one pass.

run(variants, start, end) -> {name: orders (days x 264, whole MW)}. The variant {} is the frozen rule.
Variant keys: keep (list of inputs), drop (list), bd (fit half-life, days), hurdle (multiple of cost), target ($/day), cap (MW),
              q (own-impact cost, $/MWh per MW: scalar, or days x 264), dead (zones not traded), extra (names of added inputs).
Pass-level settings: vh (covariance half-life), shr (off-diagonal weight), delay (days added to every input), X/F overrides.
"""
import os, sys
import numpy as np, pandas as pd
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path[:0] = [os.path.join(R, "common"), os.path.join(R, "newyork")]
import desk, strategy as S
Z, NZ, NH, N = S.Z, S.NZ, S.NH, S.N
D1 = "/home/user/desk/newyork/final"
CS, CL = S.COST_SUPPLY, S.COST_LOAD
SLOW = ["m10", "m40", "m600", "s40", "s600", "dow"]


def data(end="2026-12-23", d=D1):
    dart, da, lf = S.load(d, end)
    return dart, da, lf


def run(variants, start, end, dart=None, da=None, lf=None, F=None, names=None, X=None, vh=180, shr=0.5, it=150, want_mu=False, delay=0, cs=CS, cl=CL, fast=False):
    if dart is None:
        dart, da, lf = data(end)
    if F is None:
        X, F, names = S.features(dart, da, lf)
    n, K = len(X), len(names)
    dates = dart.index
    first = max(700, dates.get_indexer([pd.Timestamp(start)])[0])
    d = 0.5 ** (1 / vh)
    lagx = 2 + delay
    vs = []
    for k, v in variants.items():
        keep = [i for i, nm in enumerate(names) if (nm in v["keep"] if "keep" in v else True) and nm not in v.get("drop", []) and (nm in names[:17] or nm in v.get("extra", names[:17]))]
        vs.append((k, v, np.array(keep), v.get("bd", 1500)))
    bds = sorted({v[3] for v in vs})
    XX = {b: np.zeros((K, K)) for b in bds}; Xy = {b: np.zeros(K) for b in bds}
    W = {v[0]: np.zeros((n, N), "float32") for v in vs}
    MU = {v[0]: np.zeros((n, N), "float32") for v in vs} if want_mu else None
    M = np.kron(np.eye(NZ) - 1 / NZ, np.eye(NH)); j = np.arange(N)
    Sg = np.zeros((N, N)); wt = 0.0; inv = None; batch = []

    def solve():
        if not batch: return
        ncol = len(batch) * len(vs)
        mu = np.zeros((N, ncol)); hs, hl, tg, cap = (np.zeros(ncol) for _ in range(4)); Q = np.zeros((N, ncol)); C0 = np.zeros((N, ncol)); tag = []
        c = 0
        for i, betas in batch:
            for (k, v, keep, b), beta in zip(vs, betas):
                mu[:, c] = F[i][:, keep] @ beta
                h = v.get("hurdle", 2.0); hs[c], hl[c] = h * cs, h * cl
                tg[c] = v.get("target", 15000.0); cap[c] = v.get("cap", 50.0)
                q = v.get("q", 0.0); Q[:, c] = q[i] if np.ndim(q) == 2 else q
                C0[:, c] = cap[c]
                for z in v.get("dead", []): C0[Z.index(z) * NH:(Z.index(z) + 1) * NH, c] = 0.0
                tag.append((k, i)); c += 1
        ce = V.T @ mu; w = ce / lam[:, None]
        g = np.sqrt(np.maximum((w * (lam[:, None] * w)).sum(0), 1e-12)) / tg
        rho = g * np.median(lam); den = 1 / (g[None] * lam[:, None] + rho[None])
        z = np.clip(V @ (w / g), -C0, C0)
        Vm = V
        if fast:                                              # single precision, for many-variant passes; orders differ by at most 1 MW in rounding
            Vm = V.astype('float32'); z, mu, rho, den, hs, hl, Q, C0 = (np.asarray(a, 'float32') for a in (z, mu, rho, den, hs, hl, Q, C0))
        u = np.zeros_like(z)
        sh = 1 / (1 + 2 * Q / rho)
        for _ in range(it):
            x = Vm @ (den * (Vm.T @ (mu + rho * (z - u)))) + u
            z = np.clip(np.where(x > 0, np.maximum(x - hs / rho, 0), np.minimum(x + hl / rho, 0)) * sh, -C0, C0)
            u = x - z
        for c, (k, i) in enumerate(tag):
            W[k][i] = z[:, c]
            if want_mu: MU[k][i] = mu[:, c]
        batch.clear()

    for i in range(lagx, n):
        x2 = X[i - lagx]
        Sg *= d; Sg += np.outer(x2, x2); wt = wt * d + 1
        if i < 200: continue
        if i % 7 == 0 or inv is None:
            if i > first: solve()
            E = Sg / wt; C = shr * E; C[j, j] = np.diag(E) + 4.0
            inv = np.linalg.inv(C)
            if i >= first - 7:
                P = M @ C @ M; lam, V = np.linalg.eigh((P + P.T) / 2); lam, V = lam[NH:], V[:, NH:]
        G = inv @ F[i - lagx]
        a = F[i - lagx].T @ G; b1 = G.T @ x2
        for b in bds:
            r = 0.5 ** (1 / b); XX[b] = XX[b] * r + a; Xy[b] = Xy[b] * r + b1
        if i < first: continue
        betas = []
        for k, v, keep, b in vs:
            A = XX[b][np.ix_(keep, keep)]
            betas.append(np.linalg.solve(A + 0.02 * np.diag(np.diag(A)) + 1e-12 * np.eye(len(keep)), Xy[b][keep]))
        batch.append((i, betas))
    solve()
    f = lambda a: pd.DataFrame(a, index=dates, columns=dart.columns).loc[start:end]
    out = {k: f(w).round() for k, w in W.items()}
    return (out, {k: f(m) for k, m in MU.items()}) if want_mu else out


def pnl(w, dart, cs=CS, cl=CL, q=None):
    """Daily gross, cost and MWh. q: own-impact cost in $/MWh per MW (scalar or array), charged as q*w^2."""
    v = w.to_numpy(float); y = dart.reindex(w.index).to_numpy(float)
    c = np.clip(v, 0, None).sum(1) * cs + np.clip(-v, 0, None).sum(1) * cl
    if q is not None: c = c + (q * v * v).sum(1)
    return pd.DataFrame(dict(gross=(v * y).sum(1), cost=c, mwh=np.abs(v).sum(1)), index=w.index)


def stat(df, a=None, b=None):
    x = df.loc[a:b] if a or b else df
    r = desk.score(x); return dict(net=round(r["net"]), per_mwh=round(r["net_per_mwh"], 3), t=round(r["t"], 2), mwh_day=round(r["mwh"] / r["periods"]), sharpe=round(r["sharpe"], 2), worst=round(r["worst"]))


def log(name, period, r, note=""):
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trials.csv")
    with open(p, "a") as f: f.write(f"{name},{period},{r['per_mwh']},{r['t']},{note}\n")
