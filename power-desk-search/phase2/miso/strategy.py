"""MISO, second phase: balanced virtual supply and demand on persistent node gaps, live nodes only.

Built from the first-phase file ../../miso/strategy.py. Changes:
1. a node flagged as disconnected in any of the 30 days ending three days before delivery is removed before every fit;
2. the forecast's training sample is drawn from the node name and date, so later files cannot change past orders;
3. nodes are kept in name order, for the same reason;
4. orders at a node that is dead on the day count as not filled, and the energy left open is counted where energy prices are held.
"""
import hashlib, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "common"))
import desk

BLOCKS = [np.r_[0:6, 23], np.r_[6:11], np.r_[11:17], np.r_[17:23]]     # HE1-6+24, HE7-11, HE12-17, HE18-23 (EST all year)
HRS = np.array([7, 5, 6, 6], "float32")
LAG = 7               # newest real-time day used for delivery day t is t-LAG
HISTORY = 1560
COST = 0.25           # $/MWh on every cleared MWh
STRESS = 0.35
SCALE = 0.30          # final size: 300 MW gross base book
THR = 4.0             # MW dropped below this, per 1,000 MW base book
WIN, WLAG = 30, 3     # dead-node flags used: 30 days ending D-3


def recent(x, win=WIN, lag=WLAG):
    c = np.concatenate([np.zeros((1,) + x.shape[1:], "int32"), np.cumsum(x, 0, dtype="int32")]); e = np.maximum(np.arange(len(x)) - lag + 1, 0)
    return c[e] - c[np.maximum(e - win, 0)] > 0


class Panel:
    """dates (T), nodes (N), types (N), sp dac dal (T,N,4), flag (T,N) dead or never seen to clear as known two days later, fill (T,N,4) share of an order that clears"""
    def __init__(self, dates, nodes, types, sp, dac, dal, flag, fill, energy=None):
        self.dates, self.nodes, self.types, self.sp, self.dac, self.dal, self.fill, self.energy = dates, nodes, types, sp, dac, dal, fill, energy
        assert (nodes[1:] > nodes[:-1]).all(); self.flag = flag; self.ok = ~recent(flag); self.h = dict(sp=sp, dac=dac, dal=dal)
        self.have = np.isfinite(sp[:, :, 0]).any(1); self.hash = np.array([int.from_bytes(hashlib.blake2b(n.encode(), digest_size=8).digest(), "little") for n in nodes], "uint64")
        for k, a in self.h.items():                                     # a missing price day carries no information: repeat the day before
            if not self.have.all():
                a = a.copy()
                for i in np.where(~self.have)[0]: a[i] = a[i - 1]
                self.h[k] = a

    def at(self, d): return self.dates.get_loc(pd.Timestamp(d))


# ---------------------------------------------------------------- A: sparse minimum-variance books
MEMBERS = [(1, 45, 1e9, 120), (1, 60, 1e9, 120), (1, 90, 1e9, 120), (1, 180, 45., 120),      # flat all day
           (2, 60, 1e9, 200), (2, 90, 1e9, 200),                                            # night / day
           (4, 60, 1e9, 300), (4, 90, 1e9, 300), (4, 180, 45., 300)]                        # four blocks


def _solve(F, s, mu): return F.T @ np.linalg.solve(F @ F.T + mu * np.eye(len(s)), s)


def _sparse_book(X, hrs, a, b, L, hl, K, dates, ok, lam=.03, gross=1000., cap=20., stages=3, lag=LAG, every=2, aug=None):
    """w = ridge regression of a constant daily profit on node spreads (max Sharpe with shrinkage), pruned to K, INC MW = DEC MW"""
    B = X.shape[2]; W = np.zeros((b - a, X.shape[1], B), "float32"); f = None
    for t in range(a, b):
        if f is None or dates[t].toordinal() % every == 0:
            e = t - lag + 1; A = X[max(0, e - L):e]; idx = np.where(np.isfinite(A).all((0, 2)) & ok[t])[0]; A = np.asarray(A[:, idx], "float64")
            if aug is not None: A = np.concatenate([A, aug[e:t - 1][:, idx]])  # days D-6 to D-2 rebuilt from other public files
            A -= A.mean(1, keepdims=True); n = len(A); N = len(idx)
            s = np.sqrt(.5 ** (np.arange(n)[::-1] / hl)); s /= np.sqrt((s * s).mean()); F = (A * s[:, None, None]).reshape(n, -1)
            hv = np.tile(hrs, N); bl = np.tile(np.arange(B), N); mu = (F * F).sum() / n * lam; w = _solve(F, s, mu); act = np.arange(N * B); k0 = len(act)
            for j in range(1, stages + 1):
                k = int(round(k0 * (K / k0) ** (j / stages))); act = np.sort(act[np.argsort(-np.abs(w) / hv[act] ** .5, kind="stable")[:k]]); Fa = F[:, act].copy()
                for z in range(B):
                    m = bl[act] == z
                    if m.any(): Fa[:, m] -= Fa[:, m].mean(1, keepdims=True)
                w = _solve(Fa, s, mu)
            w = w / (np.abs(w) * hv[act]).sum() * 24 * gross
            for _ in range(6):
                w = np.clip(w, -cap, cap)
                for z in range(B):
                    m = bl[act] == z
                    if m.any(): w[m] -= w[m].mean()
                w *= 24 * gross / (np.abs(w) * hv[act]).sum()
            f = np.zeros((X.shape[1], B), "float32"); f[idx[act // B], act % B] = w
        W[t - a] = f * ok[t][:, None]                                   # a node flagged since the last refit is dropped the same day
    return W


def _ensemble(P, a, b, members=MEMBERS, aug=None, **kw):
    s4 = P.h["sp"] * HRS; S = {4: (s4, HRS), 1: (s4.sum(2, keepdims=True), np.array([24.])), 2: (np.stack([s4[:, :, 0], s4[:, :, 1:].sum(2)], -1), np.array([7., 17.]))}
    G = None
    if aug is not None: g4 = aug * HRS; G = {4: g4, 1: g4.sum(2, keepdims=True), 2: np.stack([g4[:, :, 0], g4[:, :, 1:].sum(2)], -1)}
    out = 0
    for B, L, hl, K in members:
        W = _sparse_book(*S[B], a, b, L, hl, K, P.dates, P.ok, aug=G[B] if G else None, **kw)
        out = out + (np.repeat(W, 4, 2) if B == 1 else W[:, :, [0, 1, 1, 1]] if B == 2 else W)
    return out / len(members)


# ---------------------------------------------------------------- second signal: forecast by constraint
# Shadow price of every binding constraint, day-ahead and real-time, averaged over each block. Known at the deadline (10:30 Eastern, D-1):
# day-ahead constraints to D-1 (posted 14:34 EST on D-2), real-time constraints to D-2 (posted 05:49 EST on D-1), final node prices to D-7.
CW = (1, 3, 7, 14, 30)
CPAR = dict(objective="regression", num_leaves=31, learning_rate=.05, min_data_in_leaf=500, feature_fraction=.6, bagging_fraction=.6, bagging_freq=1,
            lambda_l2=10, num_threads=1, verbose=-1, seed=1, deterministic=True, force_row_wise=True)


def constraints(frames_da, frames_rt, dates):
    """monthly tables (date, cid, name, branch, cont, h, mu) -> per day (sorted key numbers, 4 x k block means) for each market, and the key list"""
    a, r = [pd.concat(f, ignore_index=True) for f in (frames_da, frames_rt)]
    for d in (a, r): d["tx"] = np.where(d.branch.isin(["nan", "None", ""]), d.name + "|" + d["cont"], d.branch + "|" + d["cont"])
    g = pd.concat([a[["cid", "tx"]], r[["cid", "tx"]]]); mp = g[g.cid > 0].groupby("tx").cid.min()    # rows without a number take the first number of the same line and outage
    for d in (a, r):
        q = d.tx.map(mp); d["key"] = np.where(d.cid > 0, d.cid.astype(str), np.where(q.notna(), q.fillna(0).astype("int64").astype(str), d.tx))
    ks = pd.Index(sorted(set(a.key) | set(r.key))); hb = np.zeros(24, int); out = []
    for b, h in enumerate(BLOCKS): hb[h] = b
    for d in (a, r):
        i = dates.get_indexer(d.date); m = i >= 0; b = hb[d.h.values[m]]
        e = pd.DataFrame(dict(t=i[m], k=ks.get_indexer(d.key[m]), b=b, mu=d.mu.values[m] / HRS[b])).groupby(["t", "k", "b"], as_index=False).mu.sum(); L = []
        cut = np.searchsorted(e.t.values, np.arange(len(dates) + 1))
        for t in range(len(dates)):
            z = slice(cut[t], cut[t + 1]); u, v = np.unique(e.k.values[z], return_inverse=True); X = np.zeros((4, len(u)), "float32"); X[e.b.values[z], v] = e.mu.values[z]; L.append((u, X))
        out.append(L)
    return out[0], out[1], ks


def _dense(L, t0, t1, act):
    X = np.zeros((t1 - t0, len(act), 4), "float32")
    for i, t in enumerate(range(t0, t1)):
        u, x = L[t]
        if len(u): j = np.searchsorted(act, u); ok = (j < len(act)); ok[ok] = act[j[ok]] == u[ok]; X[i, j[ok]] = x[:, ok].T
    return X


def _cfeats(a, r, t):
    act = np.unique(np.concatenate([L[i][0] for L, n in ((a, t), (r, t - 1)) for i in range(max(0, t - 30), n)] + [np.zeros(0, int)])).astype(int)
    A = _dense(a, t - 31, t, act); Rr = _dense(r, t - 31, t - 1, act); G = A[:-1] - Rr; A = A[1:]; F = []
    for w in CW: F += [A[-w:].mean(0), Rr[-w:].mean(0), G[-w:].mean(0)]
    F += [np.repeat(x.mean(1, keepdims=True), 4, 1) for x in (A[-1:].mean(0), A[-7:].mean(0), Rr[-1:].mean(0), Rr[-7:].mean(0))]
    F += [(A[-7:] != 0).mean(0), (A != 0).mean(0), (Rr[-7:] != 0).mean(0), (Rr != 0).mean(0), G.std(0), np.broadcast_to(np.arange(4, dtype="float32"), F[0].shape)]
    return act, np.stack(F, -1).reshape(-1, len(F)).astype("float32")


def constraint_forecast(P, years, train=3, clip=150.):
    """per day (keys, 4 x k) forecast day-ahead minus real-time shadow price; the model is refitted each 1 January on up to three years before it"""
    import lightgbm as lgb
    a, r = P.cda, P.crt; t0 = max(32, P.dates.get_indexer([pd.Timestamp(years[0] - train, 1, 1)], method="nearest")[0]); last = min(len(P.dates), P.dates.get_indexer([pd.Timestamp(years[-1], 12, 31)], method="nearest")[0] + 1)
    act, X, Y = {}, {}, {}
    for t in range(t0, last):
        act[t], X[t] = _cfeats(a, r, t); Y[t] = (_dense(a, t, t + 1, act[t])[0] - _dense(r, t, t + 1, act[t])[0]).ravel()
    out = {}
    for y in years:
        s = P.at(pd.Timestamp(y, 1, 1)); e = min(last, s + 366); tr = [t for t in range(max(t0, s - 1 - 365 * train), s - 1) if len(Y[t])]
        g = lgb.train(CPAR, lgb.Dataset(np.concatenate([X[t] for t in tr]), np.clip(np.concatenate([Y[t] for t in tr]), -clip, clip)), 250)
        for t in range(s, e):
            if P.dates[t].year == y and len(act[t]): out[t] = (act[t], g.predict(X[t], num_threads=1).reshape(-1, 4).T.astype("float32"))
    return out


def node_forecast(P, fc, lam=1e5, win=60):
    """shift factors learned from block prices and shadow prices (ridge, pulled towards the last estimate, refitted every second day), times the constraint forecast"""
    from collections import deque
    T, N = P.sp.shape[:2]; S = np.zeros((len(P.keys), N), "float32"); w4 = np.sqrt(HRS)[:, None]; qa, qr = deque(maxlen=win), deque(maxlen=win); out = {}; P.sf_fit = []
    def prep(Y):
        f = np.isfinite(Y).all(0); Y = np.where(f, Y, 0).astype("float32"); Y -= Y[:, f].mean(1, keepdims=True) if f.any() else 0; Y[:, ~f] = 0; return Y, f
    for t in range(8, max(fc) + 1):
        for Q, L, i, Y in ((qa, P.cda, t - 1, P.h["dac"][t - 1]), (qr, P.crt, t - LAG, P.h["dac"][t - LAG] + P.h["dal"][t - LAG] - P.h["sp"][t - LAG])):
            Y, f = prep(Y.T); u, X = L[i]
            if f.any() and (len(u) or Q is qa):
                if len(u): p = X @ S[u]; p -= p[:, f].mean(1, keepdims=True); P.sf_fit.append((t, Q is qa, float((Y ** 2).sum()), float(((Y - p)[:, f] ** 2).sum())))
                Q.append((u, X, Y, f))
        if P.dates[t].toordinal() % 2 == 0:
            parts = list(qa) + list(qr); us = np.unique(np.concatenate([p[0] for p in parts])).astype(int)
            if len(us):
                n = 4 * len(parts); X = np.zeros((n, len(us)), "float32"); G = np.empty((n, N), "float32")
                for i, (u, x, Y, f) in enumerate(parts):
                    j = slice(4 * i, 4 * i + 4); X[j, np.searchsorted(us, u)] = x * w4; e = Y - x @ S[u] if len(u) else Y.copy(); e[:, ~f] = 0; G[j] = e * w4
                A = X.T @ X; A[np.diag_indices(len(us))] += lam; S[us] = np.clip(S[us] + np.linalg.solve(A, X.T @ G).astype("float32"), -1, 1)
        if t in fc: k, p = fc[t]; x = (p @ S[k]).T; out[t] = x - x.mean(0)
    return out


# ---------------------------------------------------------------- optimiser
def _forecast_book(P, o, a, b, gam=16., cost=COST, cap=20., T=365, it=60, diag=.2, K=40, hl=180, rho=4.):
    """ADMM for max mu'w - cost|w| - risk, |w|<=cap, INC MW = DEC MW per block; 40-factor risk from the last year of spreads"""
    off = a - LAG - T - 7; X0 = P.h["sp"][off:b]; pr = np.isfinite(X0).all(2); X0 = np.nan_to_num(X0); X0 = X0 - X0.sum(1, keepdims=True) / np.maximum(pr.sum(1), 1)[:, None, None]; X0[~pr] = 0; X0 = np.clip(X0, -200, 200)
    N = X0.shape[1]; zf = np.zeros((N, 4), "float32"); uf = zf.copy(); W = np.zeros((b - a, N, 4), "float32"); g = gam / 1000.
    for t in range(a, b):
        if (t - a) % 7 == 0:
            e = t - LAG + 1 - off; Z = X0[e - T:e]; live = pr[e - 30:e].all(0) & P.ok[t] & np.isfinite(o[t - a]).all(1)
            key = np.round(Z[-45:].mean(0) * 10).astype("int32"); seen = {}; rep = np.array([seen.setdefault(key[n].tobytes(), n) for n in range(N)])
            u = np.where(live & (rep == np.arange(N)))[0]; A = Z[:, u] * HRS; q = .5 ** (np.arange(T)[::-1] / hl); q = np.sqrt(q / q.sum()).astype("float32")
            A = (A * q[:, None, None]).reshape(T, -1); tot = (A * A).sum(0); _, U = np.linalg.eigh(A @ A.T); F = (U[:, -K:].T @ A).astype("float32")
            dg = np.maximum(tot - (F * F).sum(0), 0) + diag * tot + .05 * np.tile(HRS ** 2, len(u)); M = len(u); S4 = np.zeros((4, M * 4), "float32")
            for k in range(4): S4[k, k::4] = np.sqrt(tot.mean()) * 3
            G = np.concatenate([F, S4]); r = rho * g * dg; Di = (1 / (g * dg + r)).astype("float32"); GD = G * Di; S = np.linalg.inv(np.eye(K + 4) / g + GD @ G.T).astype("float32")
        zf[~P.ok[t]] = 0; p = np.where(P.ok[t][u, None], o[t - a][u], np.nan); mu = (np.nan_to_num(p - np.nanmean(p, 0)) * HRS).ravel(); th = np.tile(cost * HRS, M) / r; z = zf[u].ravel(); y = uf[u].ravel()
        for _ in range(it):
            v = Di * (mu + r * (z - y)); w = v - GD.T @ (S @ (G @ v)); s = w + y; z = np.clip(np.sign(s) * np.maximum(np.abs(s) - th, 0), -cap, cap); y = s - z
        z = z.reshape(M, 4); zf[:] = 0; uf[:] = 0; zf[u] = z; uf[u] = y.reshape(M, 4); z = np.where(np.abs(z) < .1, 0, z); nz = z != 0
        W[t - a, u] = (z - nz * (z.sum(0) / np.maximum(nz.sum(0), 1))) * P.ok[t][u, None]
    return W


# ---------------------------------------------------------------- orders
def _norm(W): return W / np.maximum((np.abs(W) * HRS).sum((1, 2), keepdims=True) / 24000., 1e-6)


def _final(W, scale=SCALE, thr=THR):
    W = np.where(np.abs(W) < thr, 0, W); nz = W != 0; W = W - nz * (W.sum(1, keepdims=True) / np.maximum(nz.sum(1, keepdims=True), 1))
    U = np.round(W * scale * 10).astype("int64")                          # units of 0.1 MW
    for t, b in zip(*np.nonzero(U.sum(1))):                               # rounding residue goes to the largest positions: supply MW = demand MW exactly
        r = int(U[t, :, b].sum()); j = np.argsort(-np.abs(U[t, :, b]), kind="stable")[:abs(r)]; U[t, j, b] -= np.sign(r)
    return (U / 10.).astype("float32")


def settle(P, W, idx, cost=COST):
    """daily table. Orders at dead nodes do not fill. Net MW left open by a failed fill earns the energy gap where it is held."""
    F = W * P.fill[idx] * np.isfinite(P.sp[idx]); q = F * HRS; sp = np.nan_to_num(P.sp[idx]); g = (q * sp).sum((1, 2)); mwh = np.abs(q).sum((1, 2)); net = q.sum(1)
    en = (net * np.nan_to_num(P.energy[idx])).sum(1) if P.energy is not None else np.zeros(len(idx))
    d = pd.DataFrame(dict(gross=g + en, cost=cost * mwh, mwh=mwh, void_mwh=(np.abs(W) * HRS).sum((1, 2)) - mwh, open_mwh=np.abs(net).sum(1), energy=en), index=P.dates[idx])
    return d[P.have[idx]]


# ---------------------------------------------------------------- data and the frozen version
def load(data_dir, last=None):
    """data_dir holds days/YYYYMMDD.npz (nodes, sp, dac, dal), cons/{da,rt}_YYYYMM.parquet and status.npz (dates, nodes, flag, fill, energy)"""
    fs = sorted(f for f in os.listdir(f"{data_dir}/days") if last is None or f[:8] <= f"{pd.Timestamp(last):%Y%m%d}"); dates = pd.date_range(fs[0][:8], fs[-1][:8]); Z = {}
    for f in fs:
        z = np.load(f"{data_dir}/days/{f}"); Z[f[:8]] = (z["nodes"].astype(str), z["sp"], z["dac"], z["dal"])
    nodes = np.array(sorted(set().union(*[set(v[0]) for v in Z.values()]))); A = [np.full((len(dates), len(nodes), 4), np.nan, "float32") for _ in range(3)]
    for k, v in Z.items():
        i = dates.get_loc(pd.Timestamp(k)); j = np.searchsorted(nodes, v[0])
        for x, y in zip(A, v[1:]): x[i, j] = y
    z = np.load(f"{data_dir}/status.npz"); i = pd.DatetimeIndex(z["dates"]).get_indexer(dates); j = pd.Index(z["nodes"].astype(str)).get_indexer(nodes); m = np.ix_(np.where(i >= 0)[0], np.where(j >= 0)[0]); n = np.ix_(i[i >= 0], j[j >= 0])
    flag = np.zeros((len(dates), len(nodes)), bool); flag[m] = z["flag"][n]; fill = np.ones(A[0].shape, "float32"); fill[m] = z["fill"][n]; en = np.full((len(dates), 4), np.nan, "float32"); en[i >= 0] = z["energy"][i[i >= 0]]
    P = Panel(dates, nodes, None, *A, flag, fill, en); c = sorted(os.listdir(f"{data_dir}/cons")); g = lambda k: [pd.read_parquet(f"{data_dir}/cons/{f}") for f in c if f.startswith(k) and (last is None or f[3:9] <= f"{pd.Timestamp(last):%Y%m}")]
    P.cda, P.crt, P.keys = constraints(g("da"), g("rt"), dates); return P


def books(P, start, end, mix=.5):
    """order book in MW per node and block, (days, nodes, 4). Always computed from 1 January of the first year, so orders do not depend on `start`"""
    start, end = pd.Timestamp(start), min(pd.Timestamp(end), P.dates[-1]); ys = list(range(start.year, end.year + 1)); q = node_forecast(P, constraint_forecast(P, ys)); out, idx = [], []
    for y in ys:
        a, b = P.at(pd.Timestamp(y, 1, 1)), P.at(min(end, pd.Timestamp(y, 12, 31))) + 1; o = np.stack([q.get(t, np.zeros(P.sp.shape[1:], "float32")) for t in range(a, b)])
        W = _norm(_norm(_ensemble(P, a, b)) + mix * _norm(_forecast_book(P, o, a, b))); out.append(_final(W)); idx.append(np.arange(a, b))
    idx = np.concatenate(idx); keep = P.dates[idx] >= start; return np.concatenate(out)[keep], idx[keep]


def positions(data_dir, start, end):
    """date, node, block (0-3), mw. mw > 0: virtual supply offered at -$500; mw < 0: virtual demand bid at the cap"""
    P = load(data_dir, end); W, i = books(P, start, end); t, n, b = np.nonzero(W); return pd.DataFrame(dict(date=P.dates[i[t]], node=P.nodes[n], block=b, mw=W[t, n, b]))


def run(data_dir, start, end, cost=COST):
    P = load(data_dir, end); return settle(P, *books(P, start, end), cost)


if __name__ == "__main__":
    print(desk.score(run(sys.argv[3], sys.argv[1], sys.argv[2])))
