"""Shared scoring: Newey-West t-statistic and the five pass marks."""
import numpy as np
import pandas as pd


def tstat(x, lags=10):
    x = np.asarray(x, float)
    e = x - x.mean()
    v = e @ e
    for k in range(1, lags + 1):
        v += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k])
    return float(x.mean() / np.sqrt(v / len(x) ** 2)) if v > 0 else 0.0


def score(gross, cost, train_t=None):
    """gross and cost are aligned daily series; returns totals and pass marks."""
    net = gross - cost
    half = len(net) // 2
    r = dict(days=len(net), start=str(net.index[0].date()), end=str(net.index[-1].date()),
             gross=gross.sum(), net=net.sum(), t=tstat(net), double_cost=(gross - 2 * cost).sum(),
             without_best_5=net.sum() - net.nlargest(5).sum(),
             half_1=net.iloc[:half].sum(), half_2=net.iloc[half:].sum(),
             by_year={int(y): round(float(v), 4) for y, v in net.groupby(net.index.year).sum().items()})
    if train_t is not None:
        r["passed"] = bool(r["t"] >= 2 and r["double_cost"] > 0 and r["without_best_5"] > 0
                           and r["half_1"] > 0 and r["half_2"] > 0 and train_t > 0)
    return {k: (round(float(v), 4) if isinstance(v, float) else v) for k, v in r.items()}
