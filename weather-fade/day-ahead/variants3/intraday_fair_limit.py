"""Intraday fair value given the auction price, traded with limit orders fixed before the auction.

Model (walk-forward, refit monthly on delivery days strictly before the month; first month after >= 12 months):
    (mid − da)/gas = w·X + b·(da/gas)
X = known-at-09:00 fundamentals in heat-rate units: da_prev_day/gas, da_prev_mean/gas, spread_d2/gas,
spread_d2_mean/gas, residual_fc (+ square), weekend, month (sin/cos), 4-hour blocks. Target clipped at the
fitting window's own 1st/99th percentiles. b < 0 (the auction over-reacts and intraday pulls back), so the
expected spread A + B·da is a falling line in da, and "trade only if |expected spread| > K" is two limit
prices fixed before the auction:  SELL if da > (A + K)/(−B),  BUY if da < (A − K)/(−B).
K is chosen on TRAIN only from {3, 5, 8, 12, 20} £/MWh: best train Sharpe among K with >= 60 traded hours in
every full train year (2023-2025), so validation has enough trades to judge.
"""
import numpy as np
import pandas as pd

from config import TRAIN_END

NAME = "intraday_fair_limit"
THESIS = ("Given known fundamentals, intraday pulls the auction back toward fair: bid sell/buy limits where the "
          "expected intraday-minus-auction spread clears the £3 cost by K.")
GRID = [3, 5, 8, 12, 20]
SLOPE_TERMS = False


def _x(d):
    g, r = d.gas_sap, d.residual_fc / 1e4
    cols = {"c": np.ones(len(d)), "pday": d.da_prev_day.fillna(d.da_prev_mean) / g, "pmean": d.da_prev_mean / g,
            "sd2": d.spread_d2.fillna(0) / g, "sd2m": d.spread_d2_mean.fillna(0) / g, "r": r, "r2": r ** 2,
            "wk": d.weekend * 1.0, "ms": np.sin(2 * np.pi * d.month / 12), "mc": np.cos(2 * np.pi * d.month / 12)}
    for h in [4, 8, 12, 16, 20]:
        cols[f"h{h}"] = ((d.hour_uk >= h) & (d.hour_uk < h + 4)) * 1.0
    return pd.DataFrame(cols, index=d.index).values


def _z(d):
    if not SLOPE_TERMS:
        return np.ones((len(d), 1))
    return np.column_stack([np.ones(len(d)), d.residual_fc / 1e4, d.hour_uk.between(16, 19) * 1.0, d.weekend * 1.0])


def fit_lines(df):
    """Walk-forward A (£) and B so that expected (mid − da) = A + B·da, using only days before each month."""
    g = df.gas_sap.values
    X, Z = _x(df), _z(df)
    xd, y = df.da.values / g, (df.mid - df.da).values / g
    A, B = np.full(len(df), np.nan), np.full(len(df), np.nan)
    mp = df.delivery_day.dt.to_period("M")
    for m in pd.period_range(df.delivery_day.min() + pd.DateOffset(months=12), df.delivery_day.max(), freq="M"):
        te = (mp == m).values
        tr = (df.delivery_day < m.start_time - pd.Timedelta(days=1)).values & ~np.isnan(y)   # D-1 intraday incomplete at decision
        if not te.any():
            continue
        yy = y[tr]
        lo, hi = np.quantile(yy, [0.01, 0.99])
        M = np.column_stack([X[tr], Z[tr] * xd[tr, None]])
        w = np.linalg.solve(M.T @ M + 1e-3 * np.eye(M.shape[1]), M.T @ np.clip(yy, lo, hi))
        A[te] = X[te] @ w[:X.shape[1]] * g[te]
        B[te] = Z[te] @ w[X.shape[1]:]
    return A, np.minimum(B, -0.03)          # keep the line falling so limit prices are defined


def _orders(df, A, B, k):
    sell_above, buy_below = (A + k) / -B, (A - k) / -B        # fixed before the auction
    pos = np.where(df.da > sell_above, -1, np.where(df.da < buy_below, 1, 0))
    return np.where(np.isnan(A), 0, pos)


def choose_k(df, A, B):
    tr = (df.delivery_day <= pd.Timestamp(TRAIN_END)).values & ~np.isnan(A) & df.mid.notna().values
    d = df[tr]
    best, best_sh = GRID[0], -np.inf
    for k in GRID:
        pos = _orders(d, A[tr], B[tr], k)
        pnl = pd.Series(np.where(pos != 0, pos * (d.mid - d.da) * 10 - 30, 0.0), index=d.index)
        per_year = pd.Series(pos != 0).groupby(d.delivery_day.dt.year.values).sum()
        if (per_year.reindex([2023, 2024, 2025], fill_value=0) < 60).any():
            continue
        daily = pnl.groupby(d.delivery_day).sum()
        sh = daily.mean() / daily.std()
        if sh > best_sh:
            best, best_sh = k, sh
    return best


def positions(df: pd.DataFrame) -> pd.DataFrame:
    A, B = fit_lines(df)
    k = choose_k(df, A, B)
    return pd.DataFrame({"position": _orders(df, A, B, k), "entry": df.da, "exit": df.mid}, index=df.index)
