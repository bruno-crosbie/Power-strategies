"""MISO desk: balanced virtual (INC/DEC) books on persistent node-level day-ahead minus real-time congestion+loss gaps.

A  'miso_ridge_ens'  average of nine sparse minimum-variance books fitted on trailing node spreads
B  'miso_ridge_ml'   A blended with a book built from a yearly refitted LightGBM forecast of node spreads

Timing: orders for day D are due 10:30 on D-1. Real-time final prices are used only up to D-7 (the file appears 2 to 6
days after the day, about 06:20 EST), day-ahead prices up to D-1 (posted about 13:00 EST on D-2).
Every order is a fixed MW quantity, price insensitive, equal INC and DEC MW in every block of hours.
"""
import calendar, datetime as dt, io, os, sys, zipfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import desk

BASE = "https://docs.misoenergy.org/marketreports/"
BLOCKS = [np.r_[0:6, 23], np.r_[6:11], np.r_[11:17], np.r_[17:23]]     # HE1-6+24, HE7-11, HE12-17, HE18-23 (EST all year)
HRS = np.array([7, 5, 6, 6], "float32")
LAG = 7               # newest real-time day used for delivery day t is t-LAG
HISTORY = 1560        # days before `start` needed: 3 years of training targets plus 400 days of features
COST = 0.20           # $/MWh on every cleared MWh
SCALE = 0.30          # final size: 300 MW gross base book
THR = 4.0             # MW dropped below this, per 1,000 MW base book
WORK = {"da": "da_expost_lmp", "rt": "rt_lmp_final"}


# ---------------------------------------------------------------- download
def _parse(b):
    t = b.decode("latin1"); d = pd.read_csv(io.StringIO(t[t.index("Node,Type,Value"):]))
    d.columns = ["node", "type", "val"] + list(range(24)); d = d.dropna(subset=["val"])
    out = {}
    for v in ("MCC", "MLC"):
        x = d[d.val == v].drop_duplicates("node").set_index("node")[list(range(24))].apply(pd.to_numeric, errors="coerce")
        out[v] = x.astype("float32")
    return out


def _save(day, da, rt, data_dir):
    a, r = _parse(da), _parse(rt); n = a["MCC"].index.intersection(r["MCC"].index).sort_values()
    dc, dl, rc, rl = [z.reindex(n).values for z in (a["MCC"], a["MLC"], r["MCC"], r["MLC"])]
    blk = lambda m: np.stack([m[:, h].mean(1) for h in BLOCKS], 1).astype("float32")
    p = _path(data_dir, day); tmp = p + ".part.npz"
    np.savez_compressed(tmp, nodes=np.array(list(n), dtype="U"), sp=blk(dc + dl - rc - rl), dac=blk(dc), dal=blk(dl)); os.replace(tmp, p)


def _path(data_dir, day): return os.path.join(data_dir, "days", f"{day:%Y%m%d}.npz")


def _month(y, m, days, data_dir):
    """monthly archives (used by MISO for older months)"""
    files = {}
    for k, f in WORK.items():
        b = desk.get(f"{BASE}{y}{m:02d}_{f}_csv.zip")
        if b is None: return False
        z = zipfile.ZipFile(io.BytesIO(b)); files[k] = {n[:8]: z for n in z.namelist() if n[:8].isdigit()}, z
    for d in days:
        s = f"{d:%Y%m%d}"
        if s in files["da"][0] and s in files["rt"][0]:
            _save(d, files["da"][1].read(f"{s}_{WORK['da']}.csv"), files["rt"][1].read(f"{s}_{WORK['rt']}.csv"), data_dir)
    return True


def _day(d, data_dir):
    s = f"{d:%Y%m%d}"; a = desk.get(f"{BASE}{s}_{WORK['da']}.csv"); r = desk.get(f"{BASE}{s}_{WORK['rt']}.csv") if a is not None else None
    if a is None or r is None: return False
    _save(d, a, r, data_dir); return True


def fetch(start, end, data_dir, history=HISTORY):
    """download start..end plus `history` days before it. Resumable. Returns the list of days that could not be found."""
    os.makedirs(os.path.join(data_dir, "days"), exist_ok=True)
    want = [d for d in pd.date_range(pd.Timestamp(start) - pd.Timedelta(days=history), end) if not os.path.exists(_path(data_dir, d))]
    old = {}; new = []
    for d in want: (old.setdefault((d.year, d.month), []) if d.year < 2023 else new).append(d)
    jobs = [(lambda k=k, v=v: _month(*k, v, data_dir)) for k, v in old.items()]
    with ThreadPoolExecutor(3) as ex: list(ex.map(lambda f: f(), jobs))
    with ThreadPoolExecutor(6) as ex: ok = list(ex.map(lambda d: _day(d, data_dir), new))
    left = {}
    for d, k in zip(new, ok):
        if not k: left.setdefault((d.year, d.month), []).append(d)
    for k, v in left.items(): _month(*k, v, data_dir)                     # moved to a monthly archive since
    return [d for d in want if not os.path.exists(_path(data_dir, d))]


# ---------------------------------------------------------------- panel
class Panel:
    def __init__(self, data_dir, first, last):
        days = [d for d in pd.date_range(first, last) if os.path.exists(_path(data_dir, d))]
        self.dates = pd.date_range(days[0], days[-1]); idx = {}
        for d in days:                                                  # nodes in order of first appearance: later data only append
            for n in np.load(_path(data_dir, d))["nodes"]: idx.setdefault(str(n), len(idx))
        self.nodes = np.array(list(idx)); sh = (len(self.dates), len(idx), 4)
        self.sp, self.dac, self.dal = [np.full(sh, np.nan, "float32") for _ in range(3)]
        for d in days:
            z = np.load(_path(data_dir, d)); i = self.dates.get_loc(d); j = [idx[str(n)] for n in z["nodes"]]
            self.sp[i, j], self.dac[i, j], self.dal[i, j] = z["sp"], z["dac"], z["dal"]
        self.have = np.isin(np.arange(len(self.dates)), self.dates.get_indexer(days))
        # a missing real-time or day-ahead day carries no information: fill the history copy with the previous day
        self.h = {}
        for k in ("sp", "dac", "dal"):
            a = getattr(self, k)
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


def _sparse_book(X, hrs, a, b, L, hl, K, dates, lam=.03, gross=1000., cap=20., stages=3):
    """w = ridge regression of a constant daily profit on node spreads (max Sharpe with shrinkage), pruned to K, INC MW = DEC MW"""
    B = X.shape[2]; W = np.zeros((b - a, X.shape[1], B), "float32"); f = None
    for t in range(a, b):
        if f is None or dates[t].toordinal() % 2 == 0:
            e = t - LAG + 1; A = X[max(0, e - L):e]; idx = np.where(np.isfinite(A).all((0, 2)))[0]; A = np.asarray(A[:, idx], "float64")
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
        W[t - a] = f
    return W


def _ensemble(P, a, b):
    s4 = P.h["sp"] * HRS; S = {4: (s4, HRS), 1: (s4.sum(2, keepdims=True), np.array([24.])), 2: (np.stack([s4[:, :, 0], s4[:, :, 1:].sum(2)], -1), np.array([7., 17.]))}
    out = 0
    for B, L, hl, K in MEMBERS:
        W = _sparse_book(*S[B], a, b, L, hl, K, P.dates)
        out = out + (np.repeat(W, 4, 2) if B == 1 else W[:, :, [0, 1, 1, 1]] if B == 2 else W)
    return out / len(MEMBERS)


# ---------------------------------------------------------------- B: LightGBM forecast
NAMES = "s1 s3 s7 s14 s30 s90 s360 sly sa7 sa30 v30 v360 d1 d7 d30 dl7 l1 l30 r1 r7 r30 blk".split(); V360 = NAMES.index("v360")


def _feats(P, d0, d1):
    b = max(0, d0 - 400); sp = P.h["sp"][b:d1]; ok = np.isfinite(sp); sp, dc, dl = [np.nan_to_num(P.h[k][b:d1]) for k in ("sp", "dac", "dal")]
    rc = dc + dl - sp; i = np.arange(d0 - b, d1 - b); F = {}
    cum = lambda x: np.concatenate([np.zeros((1,) + x.shape[1:]), np.cumsum(x, 0, dtype="float64")])
    def mean(c, w, lag): e = i - lag + 1; return ((c[np.maximum(e, 0)] - c[np.maximum(e - w, 0)]) / w).astype("float32")
    c = cum(sp)
    for w in (1, 3, 7, 14, 30, 90, 360): F[f"s{w}"] = mean(c, w, LAG)
    F["sly"] = mean(c, 31, 350)
    for w in (7, 30): F[f"sa{w}"] = np.repeat(F[f"s{w}"].mean(2, keepdims=True), 4, 2)
    c = cum(sp * sp); F["v30"] = np.sqrt(np.maximum(mean(c, 30, LAG), 0)); F["v360"] = np.sqrt(np.maximum(mean(c, 360, LAG), 0))
    c = cum(dc); F["d1"], F["d7"], F["d30"], F["dl7"] = mean(c, 1, 1), mean(c, 7, 1), mean(c, 30, 1), mean(c, 7, LAG)
    c = cum(dl); F["l1"], F["l30"] = mean(c, 1, 1), mean(c, 30, 1)
    c = cum(rc); F["r1"], F["r7"], F["r30"] = mean(c, 1, LAG), mean(c, 7, LAG), mean(c, 30, LAG)
    F["blk"] = np.broadcast_to(np.arange(4, dtype="float32"), F["s1"].shape)
    live = np.stack([ok[max(0, k - LAG - 29):k - LAG + 1].all((0, 2)) for k in i])
    return np.stack([F[k] for k in NAMES], -1), live


def _forecast(P, a, b, frac=.06, years=3, clip=60.):
    """train on the three years ending LAG days before `a`, forecast a..b-1"""
    import lightgbm as lgb
    par = dict(objective="regression", num_leaves=31, learning_rate=.05, min_data_in_leaf=2000, feature_fraction=.5, bagging_fraction=.5, bagging_freq=1,
               lambda_l2=10, num_threads=1, verbose=-1, seed=1, deterministic=True, force_row_wise=True)
    XX, Y = [], []; end = a - LAG + 1
    for s in range(max(100, a - LAG - 365 * years), end, 60):
        e = min(end, s + 60); X, live = _feats(P, s, e); y = P.sp[s:e]
        pick = np.stack([np.random.default_rng([7, P.dates[k].toordinal()]).random(y.shape[1:]) < frac for k in range(s, e)])
        m = live[..., None] & np.isfinite(y) & pick; XX.append(X[m]); Y.append(y[m])
    X = np.concatenate(XX); y = np.clip(np.concatenate(Y), -clip, clip); mod = lgb.train(par, lgb.Dataset(X, y / np.clip(X[:, V360], 1, 50)), 300)
    out = np.full((b - a,) + P.sp.shape[1:], np.nan, "float32")
    for s in range(a, b, 60):
        e = min(b, s + 60); X, live = _feats(P, s, e); q = mod.predict(X.reshape(-1, X.shape[-1]), num_threads=1).reshape(X.shape[:3]) * np.clip(X[..., V360], 1, 50)
        q[~live] = np.nan; out[s - a:e - a] = q
    return out


def _forecast_book(P, o, a, b, gam=16., cost=COST, cap=20., T=365, it=60, diag=.2, K=40, hl=180, rho=4.):
    """ADMM for max mu'w - cost|w| - risk, |w|<=cap, INC MW = DEC MW per block; 40-factor risk from the last year of spreads"""
    X0 = np.nan_to_num(P.h["sp"][a - LAG - T - 7:b]); off = a - LAG - T - 7; X0 = np.clip(X0 - X0.mean(1, keepdims=True), -200, 200)
    N = X0.shape[1]; zf = np.zeros((N, 4), "float32"); uf = zf.copy(); W = np.zeros((b - a, N, 4), "float32"); g = gam / 1000.
    for t in range(a, b):
        if (t - a) % 7 == 0:
            e = t - LAG + 1 - off; Z = X0[e - T:e]; live = (np.abs(Z[-30:]).sum((0, 2)) > 0) & np.isfinite(o[t - a]).all(1)
            key = np.round(Z[-45:].mean(0) * 10).astype("int32"); seen = {}; rep = np.array([seen.setdefault(key[n].tobytes(), n) for n in range(N)])
            u = np.where(live & (rep == np.arange(N)))[0]; A = Z[:, u] * HRS; q = .5 ** (np.arange(T)[::-1] / hl); q = np.sqrt(q / q.sum()).astype("float32")
            A = (A * q[:, None, None]).reshape(T, -1); tot = (A * A).sum(0); _, U = np.linalg.eigh(A @ A.T); F = (U[:, -K:].T @ A).astype("float32")
            dg = np.maximum(tot - (F * F).sum(0), 0) + diag * tot + .05 * np.tile(HRS ** 2, len(u)); M = len(u); S4 = np.zeros((4, M * 4), "float32")
            for k in range(4): S4[k, k::4] = np.sqrt(tot.mean()) * 3
            G = np.concatenate([F, S4]); r = rho * g * dg; Di = (1 / (g * dg + r)).astype("float32"); GD = G * Di; S = np.linalg.inv(np.eye(K + 4) / g + GD @ G.T).astype("float32")
        p = o[t - a][u]; mu = (np.nan_to_num(p - np.nanmean(p, 0)) * HRS).ravel(); th = np.tile(cost * HRS, M) / r; z = zf[u].ravel(); y = uf[u].ravel()
        for _ in range(it):
            v = Di * (mu + r * (z - y)); w = v - GD.T @ (S @ (G @ v)); s = w + y; z = np.clip(np.sign(s) * np.maximum(np.abs(s) - th, 0), -cap, cap); y = s - z
        z = z.reshape(M, 4); zf[:] = 0; uf[:] = 0; zf[u] = z; uf[u] = y.reshape(M, 4); z = np.where(np.abs(z) < .1, 0, z); nz = z != 0
        W[t - a, u] = z - nz * (z.sum(0) / np.maximum(nz.sum(0), 1))
    return W


# ---------------------------------------------------------------- orders
def _norm(W): return W / np.maximum((np.abs(W) * HRS).sum((1, 2), keepdims=True) / 24000., 1e-6)


def _final(W):
    W = np.where(np.abs(W) < THR, 0, W); nz = W != 0; W = W - nz * (W.sum(1, keepdims=True) / np.maximum(nz.sum(1, keepdims=True), 1))
    U = np.round(W * SCALE * 10).astype("int64")                          # units of 0.1 MW
    for t, b in zip(*np.nonzero(U.sum(1))):                               # rounding residue goes to the largest positions: INC MW = DEC MW exactly
        r = int(U[t, :, b].sum()); j = np.argsort(-np.abs(U[t, :, b]), kind="stable")[:abs(r)]; U[t, j, b] -= np.sign(r)
    return (U / 10.).astype("float32")


def _books(data_dir, start, end):
    start, end = pd.Timestamp(start), pd.Timestamp(end); first = pd.Timestamp(start.year, 1, 1)
    P = Panel(data_dir, first - pd.Timedelta(days=HISTORY), end); end = min(end, P.dates[-1]); out = {"miso_ridge_ens": [], "miso_ridge_ml": []}; idx = []
    for y in range(start.year, end.year + 1):                          # always work from 1 January so results do not depend on `start`
        a = P.at(pd.Timestamp(y, 1, 1)); b = P.at(min(end, pd.Timestamp(y, 12, 31))) + 1; W = _ensemble(P, a, b)
        V = _norm(_forecast_book(P, _forecast(P, a, b), a, b)); M = _norm(W + .5 * V); M = M - M.mean(1, keepdims=True)
        out["miso_ridge_ens"].append(_final(W)); out["miso_ridge_ml"].append(_final(M)); idx.append(np.arange(a, b))
    idx = np.concatenate(idx); keep = P.dates[idx] >= start
    return P, idx[keep], {k: np.concatenate(v)[keep] for k, v in out.items()}


def positions(data_dir, start, end):
    """long table per strategy: date, node, block (0-3), mw; mw > 0 is a virtual supply offer at -500, mw < 0 a virtual demand bid at the cap"""
    P, idx, W = _books(data_dir, start, end); r = {}
    for k, w in W.items():
        i, j, b = np.nonzero(w); r[k] = pd.DataFrame(dict(date=P.dates[idx[i]], node=P.nodes[j], block=b, mw=w[i, j, b]))
    return r


def run(data_dir, start, end, books=None):
    P, idx, W = books or _books(data_dir, start, end); r = {}
    for k, w in W.items():
        gross = (w * HRS * np.nan_to_num(P.sp[idx])).sum((1, 2))         # INC MW = DEC MW in every hour, so the energy component drops out
        mwh = (np.abs(w) * HRS).sum((1, 2)); d = pd.DataFrame(dict(gross=gross, cost=COST * mwh, mwh=mwh), index=P.dates[idx]); r[k] = d[P.have[idx]]
    return r


if __name__ == "__main__":
    a, b, d = sys.argv[1:4]; print("missing days:", fetch(a, b, d))
    for k, v in run(d, a, b).items(): print(k, desk.score(v))
