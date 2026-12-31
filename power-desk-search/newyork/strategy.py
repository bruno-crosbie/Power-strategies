"""New York ISO zonal virtuals: a walk-forward map of day-ahead minus real-time bias, 11 zones x 24 hours.

A  ny_zone_hour_book     virtual supply (+) and virtual load (-) at every zone and hour, cost-aware mean-variance
B  ny_congestion_neutral the same forecast with net MW held at zero in every hour (rounding aside): congestion and losses only

Orders for day D use only what is public before the 05:00 close on D-1:
  prices of both markets to D-2; day-ahead prices for D-1 (posted about 10:00 on D-2);
  real-time hours 00-03 of D-1 (posted by about 04:05); ISO load forecast file named D-1 (posted about 07:10-07:40 on D-2).
"""
import io, os, sys, zipfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import desk

Z = ["WEST", "GENESE", "CENTRL", "NORTH", "MHK VL", "CAPITL", "HUD VL", "MILLWD", "DUNWOD", "N.Y.C.", "LONGIL"]
NZ, NH = 11, 24
N = NZ * NH
BASE = "https://mis.nyiso.com/public/csv/"
FILES = {"damlbmp": "damlbmp_zone", "rtlbmp": "rtlbmp_zone", "isolf": "isolf"}
FIRST = "2002-01-01"                      # history the walk-forward fit starts from
COST_SUPPLY, COST_LOAD = 0.30, 0.17       # $/MWh cleared, see NOTES.md
CAP = 50.0                                # MW per zone and hour
TARGET = {"ny_zone_hour_book": 20000.0, "ny_congestion_neutral": 15000.0}   # $ a day of forecast volatility before the cost hurdle


# ---------------------------------------------------------------- data
def _parse(kind, blobs):
    out = []
    for name, b in blobs:
        x = pd.read_csv(io.BytesIO(b), encoding="latin1")
        x.columns = [c.strip() for c in x.columns]
        x["file"] = os.path.basename(name)[:8]
        if kind != "isolf":
            x = x.iloc[:, [0, 1, 3]].set_axis(["ts", "zone", "p"], axis=1)
            x["zone"] = x.zone.str.strip()
            x = x[x.zone.isin(Z)]
        else:
            up = {c.upper(): c for c in x.columns}
            x = pd.DataFrame(dict(ts=x.iloc[:, 0], file=x["file"], nyiso=x[up["NYISO"]], nyc=x[up["N.Y.C."]], longil=x[up["LONGIL"]]))
        out.append(x)
    x = pd.concat(out, ignore_index=True)
    x["ts"] = pd.to_datetime(x.ts)
    return x


def _month(a):
    kind, m, end, d = a
    path = os.path.join(d, f"{kind}_{m:%Y%m}.parquet")
    last = min(m + pd.offsets.MonthEnd(0), end)
    if os.path.exists(path):
        x = pd.read_parquet(path, columns=["ts"])
        if x.ts.max().normalize() >= last:
            return
    blobs = {}
    r = desk.get(f"{BASE}{kind}/{m:%Y%m}01{FILES[kind]}_csv.zip")
    if r is not None:
        z = zipfile.ZipFile(io.BytesIO(r))
        blobs = {os.path.basename(n)[:8]: z.read(n) for n in z.namelist() if n.lower().endswith(".csv")}
    for day in pd.date_range(m, last):    # days not yet in the monthly archive
        k = f"{day:%Y%m%d}"
        if k not in blobs:
            r = desk.get(f"{BASE}{kind}/{k}{FILES[kind]}.csv")
            if r is not None:
                blobs[k] = r
    blobs = {k: v for k, v in blobs.items() if pd.Timestamp(k) <= last}
    if blobs:
        x = _parse(kind, sorted(blobs.items()))
        x.to_parquet(path + ".part"); os.replace(path + ".part", path)


def fetch(start, end, data_dir):
    """Everything needed for start..end. The fit needs the history, so this always reaches back to 2002."""
    os.makedirs(data_dir, exist_ok=True)
    end = pd.Timestamp(end)
    jobs = [(k, m, end, data_dir) for k in FILES for m in pd.date_range(FIRST, end, freq="MS")]
    with ThreadPoolExecutor(5) as ex:
        list(ex.map(_month, jobs))


def _read(data_dir, kind, end):
    ms = pd.date_range(FIRST, end, freq="MS")
    L = [pd.read_parquet(p) for m in ms if os.path.exists(p := os.path.join(data_dir, f"{kind}_{m:%Y%m}.parquet"))]
    x = pd.concat(L)
    x["d"], x["h"] = x.ts.dt.normalize(), x.ts.dt.hour
    return x[x.d <= end]


def load(data_dir, end):
    """dart (day-ahead minus real-time), da: days x 264; lf: load forecast made on D-2, days x 24 per area."""
    end = pd.Timestamp(end)
    idx = pd.date_range(FIRST, end)
    cols = pd.MultiIndex.from_product([Z, range(NH)], names=["z", "h"])
    P = {}
    for k in ("damlbmp", "rtlbmp"):
        x = _read(data_dir, k, end)
        P[k] = x.pivot_table(index="d", columns=["zone", "h"], values="p", aggfunc="mean").reindex(index=idx, columns=cols)
    f = _read(data_dir, "isolf", end)
    f = f[(f.d - pd.to_datetime(f["file"])).dt.days == 1]
    lf = {c: f.pivot_table(index="d", columns="h", values=c, aggfunc="mean").reindex(index=idx, columns=range(NH)).ffill(limit=7)
          for c in ("nyiso", "nyc", "longil")}
    dart = (P["damlbmp"] - P["rtlbmp"]).fillna(0.0)
    return dart, P["damlbmp"].ffill().bfill().to_numpy(float), lf


# ---------------------------------------------------------------- forecast inputs, row D public by 05:00 on D-1
def _ew(X, H):
    return pd.DataFrame(X).ewm(halflife=H, min_periods=60).mean().to_numpy()


def _lag(X, k):
    Y = np.full(X.shape, np.nan); Y[k:] = X[:-k]
    return Y


def features(dart, da, lf):
    X = dart.clip(-150, 150).to_numpy(float)
    n = len(X)
    lev = pd.Series(da.mean(1)).rolling(7, min_periods=1).mean().clip(lower=8).to_numpy()
    r = X / lev[:, None]
    L = _lag(lev[:, None], 1); L[0] = lev[0]                  # price level known at the deadline
    cube = lambda a: a.reshape(n, NZ, NH)
    lag2 = lambda H, a=r: _lag(_ew(a, H), 2)
    rep = lambda a: np.repeat(a, NH, axis=1)
    clip3 = lambda a: np.nan_to_num(np.clip(a, -3, 3))
    F = {}
    for H in (10, 40, 600):
        F[f"m{H}"] = lag2(H)
    for H in (40, 600):                                       # neighbouring hours
        A = cube(F[f"m{H}"])
        F[f"s{H}"] = ((np.concatenate([A[:, :, :1], A[:, :, :-1]], 2) + np.concatenate([A[:, :, 1:], A[:, :, -1:]], 2)) / 2).reshape(n, N)
    we = np.asarray(dart.index.dayofweek >= 5)                # weekday or weekend bias
    a = np.full(X.shape, np.nan)
    for flag, H in ((True, 60), (False, 150)):
        k = np.where(we == flag)[0]
        e = pd.DataFrame(r[k]).ewm(halflife=H, min_periods=30).mean().to_numpy()
        pos = np.searchsorted(k, np.arange(n) - 2, side="right") - 1
        s = (we == flag) & (pos >= 0)
        a[s] = e[pos[s]]
    m150 = lag2(150)
    F["dow"] = a - m150
    y = np.nan_to_num(r - m150)                               # what the slopes explain

    def slope(u, H=300, k=0.1):                               # zone-hour slope fitted to D-2, times the driver for D
        den = _ew(u * u, H)
        with np.errstate(all="ignore"):
            den = den + k * np.nan_to_num(np.nansum(den, 1) / np.maximum((~np.isnan(den)).sum(1), 1))[:, None]
            return np.nan_to_num(_lag(_ew(y * u, H) / den, 2)) * u

    dev = lambda s, H=20: s - s.ewm(halflife=H, min_periods=20).mean().shift(1)
    night = _lag(cube(X)[:, :, :4].mean(2) / lev[:, None], 1)  # D-1, hours 00 to 03
    F["part"] = rep(night)
    F["bpart"] = slope(clip3(rep(night) * 4))
    zd = cube(da).mean(2)
    iz = {z: i for i, z in enumerate(Z)}
    one = lambda s: slope(np.repeat(clip3(np.asarray(s, float))[:, None], N, 1))
    for nm, p, q in (("ce", "CAPITL", "CENTRL"), ("li", "LONGIL", "DUNWOD"), ("we", "WEST", "GENESE")):
        F["b_" + nm] = one(dev(pd.Series((zd[:, iz[p]] - zd[:, iz[q]]) / lev).shift(1)) * 5)
    ld = {c: lf[c].mean(axis=1).reset_index(drop=True) for c in lf}
    b = ld["nyiso"]
    F["b_load"] = one(dev(b) / b.ewm(halflife=60, min_periods=20).mean().shift(1) * 10)
    F["b_loadhi"] = one(((b - b.rolling(365, min_periods=60).mean().shift(1)) / b.rolling(365, min_periods=60).std().shift(1)).clip(lower=0))
    F["b_px"] = one(dev(pd.Series(np.log(np.clip(da.mean(1), 5, None))).shift(1)) * 3)
    for c in ("nyc", "longil"):
        s = ld[c] / b
        F["b_" + c] = one(dev(s) / s * 30)
    s = np.log(lf["nyiso"].reset_index(drop=True)); s = s.sub(s.mean(axis=1), axis=0)
    F["b_shape"] = slope(clip3(np.tile((dev(s) * 20).to_numpy(float), (1, NZ))))
    return X, np.stack([np.nan_to_num(v * L) for v in F.values()], 2), list(F)


# ---------------------------------------------------------------- positions
def _book(mu, C, eig, inv, target, hs, hl, it=60):
    """max w'mu - hurdle|w| - g/2 w'Cw, |w| <= CAP (accelerated proximal gradient)."""
    w = inv @ mu
    g = np.sqrt(max(w @ C @ w, 1e-9)) / target
    if g < 1e-12:
        return np.zeros(N)
    L = g * eig
    w = np.clip(w / g, -CAP, CAP); v = w.copy(); t = 1.0
    for _ in range(it):
        u = v + (mu - g * (C @ v)) / L
        x = np.clip(np.where(u > 0, np.maximum(u - hs / L, 0), np.minimum(u + hl / L, 0)), -CAP, CAP)
        s = (1 + np.sqrt(1 + 4 * t * t)) / 2
        v = x + (t - 1) / s * (x - w); w, t = x, s
    return w


def _neutral(mu, lam, V, target, hs, hl, it=150):
    """The same problem with the 11 zones summing to zero in each hour (operator splitting)."""
    c = V.T @ mu; w = c / lam
    g = np.sqrt(max(w @ (lam * w), 1e-12)) / target
    rho = g * np.median(lam); den = 1 / (g * lam + rho)
    z = np.clip(V @ (w / g), -CAP, CAP); u = np.zeros(N)
    for _ in range(it):
        v = V @ (den * (V.T @ (mu + rho * (z - u)))) + u
        z = np.clip(np.where(v > 0, np.maximum(v - hs / rho, 0), np.minimum(v + hl / rho, 0)), -CAP, CAP)
        u = v - z
    return z


def _walk(data_dir, start, end):
    dart, da, lf = load(data_dir, end)
    X, F, names = features(dart, da, lf)
    n, K = len(X), len(names)
    first = max(700, dart.index.get_indexer([pd.Timestamp(start)])[0])
    hs, hl = 2 * COST_SUPPLY, 2 * COST_LOAD                   # trade only if the forecast clears twice the cost
    d, bd = np.exp(-np.log(2) / 180), np.exp(-np.log(2) / 1500)
    S = np.zeros((N, N)); wt = 0.0; inv = None
    XX = np.zeros((K, K)); Xy = np.zeros(K)
    M = np.kron(np.eye(NZ) - 1 / NZ, np.eye(NH))
    A, B = np.zeros((n, N)), np.zeros((n, N))
    j = np.arange(N)
    for i in range(2, n):                                     # day i; outcomes used stop at i-2
        S *= d; S += np.outer(X[i - 2], X[i - 2]); wt = wt * d + 1
        if i < 200:
            continue
        if i % 7 == 0 or inv is None:
            E = S / wt; C = 0.5 * E; C[j, j] = np.diag(E) + 4.0
            inv = np.linalg.inv(C); eig = np.linalg.norm(C, 2)
            if i >= first - 7:
                Q = M @ C @ M; lam, V = np.linalg.eigh((Q + Q.T) / 2); lam, V = lam[NH:], V[:, NH:]
        G = inv @ F[i - 2]
        XX = XX * bd + F[i - 2].T @ G; Xy = Xy * bd + G.T @ X[i - 2]
        if i < first:
            continue
        mu = F[i] @ np.linalg.solve(XX + 0.02 * np.diag(np.diag(XX)), Xy)
        A[i] = _book(mu, C, eig, inv, TARGET["ny_zone_hour_book"], hs, hl)
        B[i] = _neutral(mu, lam, V, TARGET["ny_congestion_neutral"], hs, hl)
    f = lambda W: pd.DataFrame(W, index=dart.index, columns=dart.columns).round().loc[start:end]
    return {"ny_zone_hour_book": f(A), "ny_congestion_neutral": f(B)}, dart.loc[start:end]


def positions(data_dir, start, end):
    """Whole MW per zone and hour; + is virtual supply, - is virtual load. Both are price-taking bids."""
    return _walk(data_dir, start, end)[0]


def run(data_dir, start, end):
    W, y = _walk(data_dir, start, end)
    out = {}
    for k, w in W.items():
        v, q = w.to_numpy(), y.to_numpy()
        out[k] = pd.DataFrame(dict(gross=(v * q).sum(1), cost=np.clip(v, 0, None).sum(1) * COST_SUPPLY + np.clip(-v, 0, None).sum(1) * COST_LOAD,
                                   mwh=np.abs(v).sum(1)), index=w.index)
    return out


if __name__ == "__main__":
    a, b, data = sys.argv[1:4]
    fetch(a, b, data)
    for k, df in run(data, a, b).items():
        print(k, desk.score(df, start=a, end=b))
