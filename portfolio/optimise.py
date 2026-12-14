"""Choose position-size weights for the five live models from their daily P&L.

The same search runs in the browser (docs/lab/js/portfolio.js); this file produces the published numbers and the
fixed weights used for live paper trading (portfolio/results/weights.json).

Weight = multiple of each model's own standard size (imbalance 50 MW cap, REMIT 25 MW, weather 10 MW per hour).
Search = every combination on a grid of 0 to CAP in steps of STEP for each model.
Objective = highest total P&L in the fit window with the worst peak-to-trough drawdown no deeper than DD_LIMIT.
  A Sharpe objective is scale-free (doubling every weight leaves it unchanged), so a risk limit is needed to fix
  the size of the book. A drawdown limit is the form a desk risk limit usually takes.
Checks:
  1. Fixed weights from the fit window applied unchanged to the later check window.
  2. Walk-forward: each month uses weights chosen on the previous LOOKBACK months only (3, 6 and 12 reported).
Live weights: the same search on the whole common history (FULL). They were chosen after the check, so the only
clean test of them is the live paper book from 15 Dec 2026.

Run:  python portfolio/optimise.py
"""
from __future__ import annotations

import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "portfolio" / "results"
MODELS = ["imbalance", "remit_E", "remit_I", "ridge_spread3", "ridge_limit3"]
BASE = {"imbalance": "up to 50 MW per half-hour", "remit_E": "25 MW per outage", "remit_I": "25 MW per outage",
        "ridge_spread3": "10 MW per hour", "ridge_limit3": "10 MW per hour"}
STEP, CAP = 0.5, 3.0
DD_LIMIT = 25_000.0
EXTRA_COST = 0.0                     # £/MWh on top of each strategy's own cost
FIT = ("2025-07-01", "2026-06-30")    # first date all five models have out-of-sample P&L
CHECK = ("2026-07-01", "2026-11-30")
FULL = (FIT[0], CHECK[1])             # live weights: the whole common history, chosen after the check (live is the test)
LOOKBACK = 12                         # months, walk-forward


def matrix(extra_cost=EXTRA_COST):
    h = pd.read_csv(RES / "daily_history.csv")
    h["net"] = h.pnl_gbp - extra_cost * h.mwh
    P = h.pivot_table(index="day", columns="model", values="net", aggfunc="sum").reindex(columns=MODELS)
    have = P.notna()
    return P.fillna(0.0), have


def stats(x: np.ndarray) -> dict:
    cum = np.cumsum(x)
    dd = float((cum - np.maximum.accumulate(np.maximum(cum, 0))).min()) if len(x) else 0.0
    sd = x.std(ddof=1) if len(x) > 1 else 0
    return {"pnl": round(float(x.sum())), "sharpe": round(float(x.mean() / sd * np.sqrt(365)), 2) if sd > 0 else 0.0,
            "max_dd": round(dd), "days": int(len(x))}


GRID = np.array(list(itertools.product(np.arange(0, CAP + 1e-9, STEP), repeat=len(MODELS))))


def best(P: np.ndarray, dd_limit=DD_LIMIT, caps=None) -> np.ndarray:
    W = GRID if caps is None else GRID[(GRID <= np.asarray(caps)).all(1)]
    port = P @ W.T                                  # days × combos
    cum = np.cumsum(port, 0)
    dd = (cum - np.maximum.accumulate(np.maximum(cum, 0), 0)).min(0)
    tot = cum[-1]
    ok = dd >= -dd_limit
    if not ok.any():
        return np.zeros(len(MODELS))
    score = np.where(ok, tot - 1e-6 * W.sum(1), -np.inf)        # ties: smaller book
    return W[int(np.argmax(score))]


def window(P, a, b):
    return P.loc[(P.index >= a) & (P.index <= b)]


def walk_forward(P: pd.DataFrame, a, b, lookback=LOOKBACK, dd_limit=DD_LIMIT):
    days = window(P, a, b).index
    months = sorted({d[:7] for d in days})
    out, log = [], []
    for m in months:
        start = (pd.Timestamp(m + "-01") - pd.DateOffset(months=lookback)).strftime("%Y-%m-%d")
        hist = P.loc[(P.index >= start) & (P.index < m + "-01")]
        w = best(hist.to_numpy(), dd_limit)
        cur = P.loc[[d for d in days if d.startswith(m)]]
        out.append(cur.to_numpy() @ w)
        log.append({"month": m, "weights": dict(zip(MODELS, w.tolist())), "pnl": round(float((cur.to_numpy() @ w).sum()))})
    return np.concatenate(out) if out else np.array([]), log


def main():
    P, have = matrix()
    fitP, chk = window(P, *FIT), window(P, *CHECK)
    w = best(fitP.to_numpy())
    full = window(P, *FULL)
    w_live = best(full.to_numpy())
    eq = np.ones(len(MODELS))
    corr = window(P, FIT[0], CHECK[1]).corr().round(2)
    single = {m: {"fit": stats(fitP[m].to_numpy()), "check": stats(chk[m].to_numpy())} for m in MODELS}
    wf, wf_log = walk_forward(P, FIT[0], CHECK[1])
    res = {
        "settings": {"step": STEP, "cap": CAP, "dd_limit_gbp": DD_LIMIT, "extra_cost_gbp_mwh": EXTRA_COST,
                     "fit": FIT, "check": CHECK, "full": FULL, "lookback_months": LOOKBACK, "combinations": int(len(GRID))},
        "base_size": BASE,
        "weights": dict(zip(MODELS, w_live.tolist())),
        "live_weights_backtest": stats(full.to_numpy() @ w_live),
        "fit_weights": dict(zip(MODELS, w.tolist())),
        "optimised": {"fit": stats(fitP.to_numpy() @ w), "check": stats(chk.to_numpy() @ w)},
        "equal_1x": {"fit": stats(fitP.to_numpy() @ eq), "check": stats(chk.to_numpy() @ eq)},
        "single_1x": single,
        "walk_forward": {"stats": stats(wf), "months": wf_log,
                         "by_lookback": {lb: stats(walk_forward(P, FIT[0], CHECK[1], lookback=lb)[0]) for lb in (3, 6, 12)}},
        "correlation": corr.to_dict(),
    }
    (RES / "weights.json").write_text(json.dumps(res, indent=1))
    for k in ("weights", "live_weights_backtest", "fit_weights", "optimised", "equal_1x"):
        print(k, res[k])
    print("walk-forward", res["walk_forward"]["by_lookback"])
    print(corr)
    for m in MODELS:
        print(m, single[m])


if __name__ == "__main__":
    main()
