"""Shared price loading, costs, position sizing and scoring for ideas 1 to 4."""
import os
import numpy as np
import pandas as pd

FUT = os.environ.get("FUTURES_DIR", "/home/user/robcarver17/pysystemtrade/data/futures")
TRAIN_END, TEST_START, TEST_END = "2014-12-31", "2015-01-02", "2024-03-28"
_cache = {}


def load(sym):
    """Daily close, one-day return of the held contract, cost per side and roll flag."""
    if sym in _cache:
        return _cache[sym]
    m = pd.read_csv(f"{FUT}/multiple_prices_csv/{sym}.csv", parse_dates=[0], index_col=0)
    a = pd.read_csv(f"{FUT}/adjusted_prices_csv/{sym}.csv", parse_dates=[0], index_col=0).iloc[:, 0]
    m = m.dropna(subset=["PRICE"])
    day = lambda x: x.groupby(x.index.normalize()).last()
    px, con, adj = day(m.PRICE), day(m.PRICE_CONTRACT), day(a.dropna())
    idx = px.index.intersection(adj.index)
    idx = idx[idx.dayofweek < 5]
    px, con, adj = px[idx], con[idx], adj[idx]
    # The adjusted series steps by the price change of the contract held, so rolls add no false profit.
    ret = adj.diff() / px.shift(1)
    cfg = pd.read_csv(f"{FUT}/csvconfig/instrumentconfig.csv", index_col=0).loc[sym]
    spr = pd.read_csv(f"{FUT}/csvconfig/spreadcosts.csv", index_col=0).loc[sym].iloc[0]
    cost = (spr + cfg.PerBlock / cfg.Pointsize) / px
    out = pd.DataFrame(dict(px=px, ret=ret, cost=cost, roll=(con != con.shift(1)).astype(float)))
    out.iloc[0, out.columns.get_loc("roll")] = 0
    _cache[sym] = out
    return out


def panel(syms):
    d = {s: load(s) for s in syms}
    cal = d[syms[0]].index
    for s in syms[1:]:
        cal = cal.intersection(d[s].index)
    # Returns on days missing from one market are carried to the next shared day.
    out = {}
    for s in syms:
        x = d[s]
        lvl = (1 + x.ret.fillna(0)).cumprod().reindex(cal)
        roll = x.roll.cumsum().reindex(cal).diff().clip(0, 1).fillna(0)
        out[s] = pd.DataFrame(dict(px=x.px.reindex(cal), ret=lvl.pct_change(), cost=x.cost.reindex(cal), roll=roll))
    return cal, out


def run(signal, legs, cost_mult=1.0):
    """signal: daily series in [-1, 1]; legs: {symbol: +1 or -1}. Returns daily net and gross profit."""
    cal, p = panel(list(legs))
    unit = sum(w * p[s].ret for s, w in legs.items())
    vol = unit.rolling(60, min_periods=40).std() * np.sqrt(252)
    size = (0.10 / vol).clip(upper=3)
    want = (signal.reindex(cal) * size)
    want = want.where(cal.dayofweek == 2)          # read on Wednesday
    want = want.ffill(limit=7).fillna(0)
    held = want.shift(1).fillna(0)                 # traded at the next close
    gross = held.shift(1).fillna(0) * unit         # earns from the close after that
    cost = 0
    for s, w in legs.items():
        cost = cost + held.diff().abs().fillna(0) * p[s].cost + 2 * held.abs() * p[s].roll * p[s].cost
    return pd.DataFrame(dict(net=(gross - cost_mult * cost).fillna(0), gross=gross.fillna(0), pos=held))


def tstat(x, lags=10):
    x = np.asarray(x, float)
    n = len(x)
    e = x - x.mean()
    v = e @ e / n
    for k in range(1, min(lags, n - 1) + 1):
        v += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return x.mean() / np.sqrt(v / n) if v > 0 else 0.0


def score(r, start, end):
    r = r.loc[start:end]
    live = r[r.pos.shift(1).fillna(0) != 0]
    yrs = (r.index[-1] - r.index[0]).days / 365.25
    n = r.net
    return dict(t=round(tstat(n), 2), gross_t=round(tstat(r.gross), 2), net_total_pct=round(100 * n.sum(), 1),
                net_per_year_pct=round(100 * n.sum() / yrs, 2), gross_total_pct=round(100 * r.gross.sum(), 1),
                sharpe=round(n.mean() / n.std() * 252 ** .5, 2) if n.std() else 0,
                without_best5_pct=round(100 * (n.sum() - n.nlargest(5).sum()), 1),
                worst_drawdown_pct=round(100 * (n.cumsum() - n.cumsum().cummax()).min(), 1),
                days_held=len(live), first=str(r.index[0])[:10], last=str(r.index[-1])[:10])
