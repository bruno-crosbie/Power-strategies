"""Tests 1 and 2: where the money comes from, how a frozen model ages, and how often to refit. See RULES.md.
Run: python adaptation/update.py  -> adaptation/results/{sources,ageing,update_grid}.json, data/grid_pnl.npz"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "rolling"))
from engine import Data, FEATS   # noqa: E402

D = Data(); n = len(D.s); y = np.clip(D.s, -100, 100)
idx = lambda s: int((pd.Timestamp(s, tz="UTC") - D.days[0]) / pd.Timedelta(days=1))
E0, L0, END = idx("2022-01-01"), idx("2024-01-01"), D.D
ALPHA = 0.1


def fit(d, window):
    a, e = D.row0[max(0, d - 1 - window)], D.row0[d - 1]
    ix = np.arange(a, e)[D.ok[a:e]]
    X = D.X[ix]; mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = np.clip((X - mu) / sd, -3, 3); zm = Z.mean(0); ym = y[ix].mean()
    b = np.linalg.solve((Z - zm).T @ (Z - zm) / len(ix) + ALPHA * np.eye(Z.shape[1]), (Z - zm).T @ (y[ix] - ym) / len(ix))
    return mu, sd, zm, ym, b


def predict(m, a, e):
    mu, sd, zm, ym, b = m
    return ym + (np.clip((np.nan_to_num(D.X[a:e]) - mu) / sd, -3, 3) - zm) @ b


def pnl_of(pred, cost=1.0):
    """Common trading rule on half-hourly forecasts; returns half-hourly P&L and position."""
    ok = D.ok & np.isfinite(pred); p = np.nan_to_num(pred); m = np.abs(p)
    pos = np.where(ok & (m >= 5), np.sign(p) * 50 * np.minimum(1, m / 20), 0)
    return pos * .5 * np.nan_to_num(D.s) - cost * np.abs(pos) * .5, pos


def daily(x): return np.bincount(D.day, x, D.D)


def r2(pred, a, e):
    r = slice(D.row0[a], D.row0[e]); k = D.ok[r] & np.isfinite(pred[r])
    return 1 - ((y[r][k] - pred[r][k]) ** 2).sum() / (y[r][k] ** 2).sum()


def stats(pred, a, e, cost=1.0):
    h, pos = pnl_of(pred, cost); d = daily(h)[a:e]; r = slice(D.row0[a], D.row0[e])
    cum = np.cumsum(d); mwh = np.abs(pos[r]).sum() / 2
    return dict(pnl=round(d.sum()), sharpe=round(float(d.mean() / d.std(ddof=1) * 365 ** .5), 2) if d.std() > 0 else 0.0,
                dd=round(float((np.maximum.accumulate(np.maximum(cum, 0)) - cum).max())), per_mwh=round(float(h[r].sum() / max(mwh, 1)), 2),
                mwh=round(float(mwh)), r2=round(100 * float(r2(pred, a, e)), 3))


def walk(window, every):
    pred = np.full(n, np.nan); m = None
    for d in range(E0, END, every if every else END):
        a, e = D.row0[d], D.row0[min(END, d + every) if every else END]
        pred[a:e] = predict(fit(d, window), a, e)
    return pred


if __name__ == "__main__":
    out = ROOT / "results"; (ROOT / "data").mkdir(exist_ok=True)
    # Test 2 grid
    W = [30, 90, 180, 365, 730, 9999]; EV = [1, 7, 30, 90, 180, 365, 0]
    grid, P, keys = [], [], []
    for w in W:
        for ev in EV:
            p = walk(w, ev); keys.append((w, ev)); P.append(daily(pnl_of(p)[0]))
            grid.append(dict(window=w, every=ev, early=stats(p, E0, L0), later=stats(p, L0, END)))
            if (w, ev) == (365, 7): ref = p
    json.dump(grid, open(out / "update_grid.json", "w"))
    np.savez(ROOT / "data/grid_pnl.npz", keys=np.array(keys), pnl=np.array(P), ref=ref)

    # Ageing: freeze at every 30-day step, score later 30-day blocks against a fresh model on the same block
    starts = list(range(idx("2022-07-02"), END - 30, 30)); models = {d: fit(d, 365) for d in starts}
    rows = []
    for d in starts:
        a, e = D.row0[d], D.row0[d + 30]; ok = D.ok[a:e]; yy = y[a:e][ok]
        for k in range(24):
            if d - 30 * k not in models: break
            p = predict(models[d - 30 * k], a, e); full = np.full(n, np.nan); full[a:e] = p
            h, pos = pnl_of(full)
            rows.append((d, k, ((yy - p[ok]) ** 2).sum(), (yy ** 2).sum(), h[a:e].sum(), np.abs(pos[a:e]).sum() / 2))
    A = pd.DataFrame(rows, columns="d k sse sst pnl mwh".split()); full = A.groupby("d").k.max()
    age = []
    for name, lo, hi in [("all", 0, END), ("early", 0, L0), ("later", L0, END)]:
        B = A[(A.d >= lo) & (A.d < hi)]; fresh = B[B.k == 0].set_index("d")
        for k, g in B.groupby("k"):
            f = fresh.loc[g.d]
            df = (g.pnl.values - f.pnl.values)
            age.append(dict(period=name, age=int(k) * 30, months=len(g), r2=round(100 * (1 - g.sse.sum() / g.sst.sum()), 2), r2_fresh=round(100 * (1 - f.sse.sum() / f.sst.sum()), 2),
                            pnl_m=round(g.pnl.mean()), pnl_m_fresh=round(f.pnl.mean()), t=round(float(df.mean() / (df.std(ddof=1) / len(df) ** .5)), 2) if k else None))
    json.dump(age, open(out / "ageing.json", "w"))

    # Test 1
    yr = D.days.year.to_numpy(); hyr = yr[D.day]; niv = pd.read_parquet(ROOT.parent / "rolling/data/dataset.parquet").niv.to_numpy()
    persist = np.where(np.isfinite(D.X[:, FEATS.index("spread_mean_2h")]), D.X[:, FEATS.index("spread_mean_2h")], np.nan)
    shape = D.X[:, FEATS.index("shape_28d")]; nivl = -0.0 + D.X[:, FEATS.index("niv_last")] / 300 * 20
    rules = {"Always long (buy MID, settle SIP)": np.full(n, 20.0), "Usual shape of the day (28-day median)": shape,
             "Last 2 h spread continues": persist, "Last known system length continues": nivl, "Ridge model, 365 days, weekly refit": ref}
    src = dict(rules=[], conc={}, side={}, year_market=[])
    for k, p in rules.items():
        p = p.copy(); p[: D.row0[E0]] = np.nan; h, pos = pnl_of(p)
        src["rules"].append(dict(name=k, years=[dict(year=int(q), pnl=round(h[hyr == q].sum()), per_mwh=round(h[hyr == q].sum() / max(np.abs(pos[hyr == q]).sum() / 2, 1), 2)) for q in range(2022, 2027)],
                                 early=stats(p, E0, L0), later=stats(p, L0, END), later_cost3=stats(p, L0, END, 3.0)))
    h, pos = pnl_of(ref); tr = h[pos != 0]; o = np.sort(tr)[::-1]; m = len(o)
    src["conc"] = dict(trades=m, total=round(tr.sum()), top1=round(o[: m // 100].sum()), top5=round(o[: m // 20].sum()), bottom1=round(o[-(m // 100):].sum()), hit=round(100 * (tr > 0).mean(), 1))
    for nm, q in [("system short", niv > 0), ("system long", niv <= 0), ("|NIV| above 500 MWh", np.abs(niv) > 500), ("|NIV| below 200 MWh", np.abs(niv) < 200)]:
        src["side"][nm] = dict(pnl=round(h[q].sum()), share_hh=round(100 * q[D.row0[E0]:].mean(), 1))
    src["side"]["bought (long)"] = round(h[pos > 0].sum()); src["side"]["sold (short)"] = round(h[pos < 0].sum())
    for q in range(2021, 2027):
        k = (hyr == q) & D.ok
        src["year_market"].append(dict(year=q, abs_spread=round(np.abs(D.s[k]).mean(), 1), sd=round(D.s[k].std(), 1), abs_niv=round(np.abs(niv[k]).mean()), autocorr=round(np.corrcoef(D.s[k][5:], D.s[k][:-5])[0, 1], 3)))
    json.dump(src, open(out / "sources.json", "w"), indent=1)
