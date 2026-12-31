"""Scores every Test 4 model. Run: python adaptation/score_overfit.py -> adaptation/results/overfit.json"""
import json
import numpy as np
from update import D, E0, L0, END, y, stats, fit, predict, n, ROOT, FEATS

def walk30(w, every=30):
    p = np.full(n, np.nan)
    for d in range(E0, END, every): a, e = D.row0[d], D.row0[min(END, d + every)]; p[a:e] = predict(fit(d, w), a, e)
    return p
RIDGE = {30: walk30(30), 90: walk30(90), 365: walk30(365, 90)}      # same refit dates as the large models
PER = dict(early=(E0, L0), later=(L0, END))
loss = lambda p: np.bincount(D.day, np.where(D.ok & np.isfinite(p), (y - np.nan_to_num(p)) ** 2, 0), D.D)
def paired(p, q):                                     # daily t of (loss of q - loss of p): positive = p better
    d = loss(q) - loss(p); r = {}
    for k, (a, e) in PER.items(): x = d[a:e]; r[k] = round(float(x.mean() / (x.std(ddof=1) / len(x) ** .5)), 2)
    return r
def shape(w):                                         # mean spread for this half-hour over the training window
    p = np.full(n, np.nan); hh = np.arange(n) - D.row0[D.day]
    for d in range(E0, END, 30):
        a, e = D.row0[max(0, d - 1 - w)], D.row0[d - 1]; k = D.ok[a:e]; t = np.bincount(hh[a:e][k], y[a:e][k], 48) / np.maximum(1, np.bincount(hh[a:e][k], minlength=48))
        q = slice(D.row0[d], D.row0[min(END, d + 30)]); p[q] = t[hh[q]]
    return p
def corr(p, q, a, e): r = slice(D.row0[a], D.row0[e]); k = np.isfinite(p[r]) & np.isfinite(q[r]); return round(float(np.corrcoef(p[r][k], q[r][k])[0, 1]), 2)

out = dict(models=[], tests={}, ridge={w: {k: stats(p, *v) for k, v in PER.items()} for w, p in RIDGE.items()}, ensemble=[], looks_like={})
store = {}
for f in sorted((ROOT / "data").glob("pred_T*_s*.npz")):
    T, s = int(f.stem.split("_T")[1].split("_")[0]), int(f.stem.split("_s")[1]); Z = np.load(f); PR = Z["pred"]; PL = Z["plac"]
    for i, (P, lam) in enumerate(Z["keys"]):
        p = PR[i].astype(float); store[T, s, int(P), float(lam)] = p; m = dict(T=T, seed=s, P=int(P), lam=float(lam), fit=round(float(np.nanmean(Z["fitr2"][i])), 3), size=round(float(np.nanstd(p[D.row0[E0]:])), 2))
        for k, v in PER.items():
            m[k] = dict(stats(p, *v), corr=corr(p, y, *v), gross=stats(p, *v, 0.0)['per_mwh'])
            if T != 365: m["placebo_" + k] = stats(PL[i].astype(float), *v)["r2"]
        out["models"].append(m)
for T in sorted({k[0] for k in store}):
    big = store[T, 0, -1, 0.0]; tests = dict(ridge_same_window=paired(big, RIDGE[T]), ridge_365=paired(big, RIDGE[365]), zero=paired(big, np.zeros(n)))
    M = [m for m in out["models"] if m["T"] == T and m["seed"] == 0]
    for name, sel in [("small", lambda m: 0 < m["P"] < T * 12 and m["lam"] == 0), ("penalised", lambda m: m["P"] == -1 and m["lam"] > 0), ("at_T", lambda m: m["P"] == T * 48 and m["lam"] == 0)]:
        c = [m for m in M if sel(m)]
        if not c: continue
        r = {}
        for k in PER: b = max(c, key=lambda m: m[k]["r2"]); r[k] = dict(P=b["P"], lam=b["lam"], r2=b[k]["r2"], t=paired(big, store[T, 0, b["P"], b["lam"]])[k])
        tests[name] = r
    out["tests"][T] = tests
    out["looks_like"][T] = {k: dict(ridge=corr(big, RIDGE[T], *v), shape=corr(big, shape(T), *v)) for k, v in PER.items()}
    out["shape_%d" % T] = {k: stats(shape(T), *v) for k, v in PER.items()}
for P in sorted({k[2] for k in store if k[0] == 30 and k[1] == 2}):
    e = np.mean([store[30, s, P, 0.0] for s in (0, 1, 2)], 0); out["ensemble"].append(dict(P=P, **{k: stats(e, *v) for k, v in PER.items()}))
f = ROOT / "data/price_T30_s0.npz"
if f.exists():
    import pandas as pd
    mid = pd.read_parquet(ROOT.parent / "rolling/data/dataset.parquet").mid.ffill(); Z = np.load(f)
    act = mid.clip(-500, 500).to_numpy(); base = Z["base"].astype(float); ref = {"last known price": mid.shift(5).to_numpy(), "same time yesterday": mid.shift(48).to_numpy()}
    good = D.ok & np.isfinite(base)
    def score(p): return {k: dict(r2=round(100 * float(1 - ((act - p)[q] ** 2).sum() / ((act - base)[q] ** 2).sum()), 1), mae=round(float(np.abs(act - p)[q].mean()), 2)) for k, (a, e) in PER.items() for q in [np.flatnonzero(good & np.isfinite(p) & (D.day >= a) & (D.day < e))]}
    day_loss = lambda p: np.bincount(D.day[good], ((act - p) ** 2)[good], D.D); L = {}
    out["price"] = dict(refs={k: score(v) for k, v in ref.items()}, models=[])
    for i, (P, lam) in enumerate(Z["keys"]):
        p = Z["pred"][i].astype(float); L[int(P), float(lam)] = day_loss(p); out["price"]["models"].append(dict(P=int(P), lam=float(lam), fit=round(float(np.nanmean(Z["fitr2"][i])), 3), **score(p)))
    # 15-input ridge on the same rows, same 30-day window, penalty 0.001 per input as in the best large model
    X = np.column_stack([D.X, mid.shift(5), mid.shift(48)]); okx = np.isfinite(X).all(1); lin = np.full(n, np.nan)
    for d in range(E0, END, 30):
        ix = np.arange(D.row0[d - 31], D.row0[d - 1]); ix = ix[okx[ix]]; m, sd = X[ix].mean(0), X[ix].std(0) + 1e-9
        F = np.clip((X[ix] - m) / sd, -3, 3); fm = F.mean(0); b = np.linalg.solve((F - fm).T @ (F - fm) / len(ix) + 1e-3 * 15 * np.eye(15), (F - fm).T @ (act[ix] - act[ix].mean()) / len(ix))
        q = np.arange(D.row0[d], D.row0[min(END, d + 30)]); lin[q] = act[ix].mean() + (np.clip((np.nan_to_num(X[q]) - m) / sd, -3, 3) - fm) @ b
    out["price"]["linear"] = score(lin); L["lin"] = day_loss(lin); out["price"]["big_penalised"] = []
    for k, (a, e) in PER.items():
        for name, q in [("300 neurons, same penalty", (300, .001)), ("100 neurons, no penalty", (100, 0.0)), ("15-input linear ridge", "lin"), ("memorising, infinite", (-1, 0.0))]:
            x = (L[q] - L[-1, .001])[a:e]; out["price"]["big_penalised"].append(dict(period=k, against=name, t=round(float(x.mean() / (x.std(ddof=1) / len(x) ** .5)), 2)))
    out["price"]["t"] = []
    for k, (a, e) in PER.items():
        for name, c in [("best small", [m for m in out["price"]["models"] if 0 < m["P"] < 360 and m["lam"] == 0]), ("best penalised, same size", [m for m in out["price"]["models"] if m["P"] == -1 and m["lam"] > 0]), ("best penalised small", [m for m in out["price"]["models"] if 0 < m["P"] < 360 and m["lam"] > 0])]:
            b = max(c, key=lambda m: m[k]["r2"]); x = (L[b["P"], b["lam"]] - L[-1, 0.0])[a:e]; out["price"]["t"].append(dict(period=k, against=name, P=b["P"], lam=b["lam"], r2=b[k]["r2"], t=round(float(x.mean() / (x.std(ddof=1) / len(x) ** .5)), 2)))
json.dump(out, open(ROOT / "results/overfit.json", "w"))
for m in out["models"]:
    if m["seed"] == 0 and m["lam"] in (0, .1): print(m["T"], m["P"], m["lam"], m["fit"], m["size"], *[(m[k]["r2"], m[k]["pnl"], m[k]["sharpe"], m[k]["corr"], m[k]["gross"]) for k in PER], m.get("placebo_early"), m.get("placebo_later"))
print(json.dumps({k: out[k] for k in out if k != "models"}, indent=0))
