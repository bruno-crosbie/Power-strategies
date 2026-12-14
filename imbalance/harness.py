"""Shared scorer for every variant in the swarm.

A variant is a Python file in variants/ that defines `make()` returning an object with:
    name: str                  short id, e.g. "persistence"
    idea: str                  one plain-English sentence
    fit(train: DataFrame)      learn from rows whose outcome is known
    position(X: DataFrame)     -> array of MW in [-MAX_MW, MAX_MW] (+ = long: buy at MID, paid SIP)

The harness walks forward month by month: before each month it calls fit() on every earlier row
(from Jan 2024), then position() on that month. Nothing about the month leaks into its own model.

  python harness.py valid              score every variant on Jul-Dec 2025 (ranking happens here)
  python harness.py test NAME [NAME]   run named survivors ONCE on the locked Jan-Nov 2026 test
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

import features
from config import COST_PER_MWH, MAX_MW, RESULTS, SLIPPAGE_STRESS, START, TEST_END, TRAIN_END, VALID_END

PERIODS = {"valid": (TRAIN_END, VALID_END), "test": (VALID_END, TEST_END)}
VARIANT_DIR = Path(__file__).resolve().parent / "variants"
OUT = RESULTS / "variants"
OUT.mkdir(parents=True, exist_ok=True)


def load_variant(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.make()


def walk_forward(variant, df: pd.DataFrame, period: str) -> pd.DataFrame:
    a, b = PERIODS[period]
    out = []
    for m in pd.date_range(a, b, freq="MS", inclusive="left"):
        nxt = m + pd.offsets.MonthBegin(1)
        train = df[(df.start >= START) & (df.start < m) & df.spread.notna()]
        month = df[(df.start >= m) & (df.start < nxt)].copy()
        variant.fit(train.copy())
        pos = np.asarray(variant.position(month.copy()), dtype=float)
        month["pos"] = np.clip(np.nan_to_num(pos), -MAX_MW, MAX_MW)
        out.append(month)
    t = pd.concat(out, ignore_index=True)
    t = t[t.spread.notna()].copy()
    mwh = t.pos.abs() * 0.5
    t["pnl_gross"] = t.pos * 0.5 * t.spread
    t["pnl"] = t.pnl_gross - mwh * COST_PER_MWH
    t["pnl_stress"] = t.pnl - mwh * SLIPPAGE_STRESS
    return t


def metrics(t: pd.DataFrame) -> dict:
    traded = t[t.pos != 0]
    mwh = (t.pos.abs() * 0.5).sum()
    daily = t.groupby(t.start.dt.tz_convert("Europe/London").dt.date).pnl.sum()
    cum = daily.cumsum()
    dd = float((cum - cum.cummax()).min()) if len(cum) else 0.0
    monthly = t.groupby(t.start.dt.strftime("%Y-%m")).pnl.sum()
    top = traded.pnl.abs().quantile(0.99) if len(traded) else 0
    ex_top = float(traded[traded.pnl.abs() <= top].pnl.sum()) if len(traded) else 0.0
    return {
        "pnl_gbp": round(float(t.pnl.sum())),
        "pnl_stress_gbp": round(float(t.pnl_stress.sum())),
        "pnl_ex_top1pct_gbp": round(ex_top),
        "mwh_traded": round(float(mwh)),
        "gbp_per_mwh": round(float(t.pnl.sum() / mwh), 2) if mwh else 0.0,
        "trades": int(len(traded)),
        "share_of_periods_traded": round(len(traded) / max(1, len(t)), 3),
        "hit_rate": round(float((np.sign(traded.pos) == np.sign(traded.spread))[traded.spread != 0].mean()), 3) if len(traded) else None,
        "sharpe": round(float(daily.mean() / daily.std() * np.sqrt(365)), 2) if daily.std() > 0 else 0.0,
        "max_drawdown_gbp": round(dd),
        "worst_month_gbp": round(float(monthly.min())) if len(monthly) else 0,
        "avg_month_gbp": round(float(monthly.mean())) if len(monthly) else 0,
        "positive_months": f"{int((monthly > 0).sum())}/{len(monthly)}",
    }


def run(period: str, names: list[str] | None = None):
    df = features.load()
    files = sorted(p for p in VARIANT_DIR.glob("*.py") if not p.name.startswith("_"))
    if names:
        files = [p for p in files if p.stem in names]
    board = []
    for f in files:
        t0 = time.time()
        v = load_variant(f)
        t = walk_forward(v, df, period)
        m = metrics(t)
        m.update(name=v.name, idea=v.idea, file=f.name, seconds=round(time.time() - t0))
        t[["start", "pos", "spread", "niv", "sip", "mid", "pnl", "sp"]].to_parquet(OUT / f"{v.name}_{period}.parquet")
        board.append(m)
        print(f"{v.name:28s} P&L £{m['pnl_gbp']:>10,}  stress £{m['pnl_stress_gbp']:>10,}  hit {m['hit_rate']}  "
              f"sharpe {m['sharpe']}  dd £{m['max_drawdown_gbp']:,}  trades {m['trades']}", flush=True)
    path = RESULTS / f"leaderboard_{period}.json"
    old = {r["name"]: r for r in json.loads(path.read_text())} if path.exists() and names else {}
    for r in board:
        old[r["name"]] = r
    rows = sorted(old.values(), key=lambda r: r["pnl_stress_gbp"], reverse=True)
    path.write_text(json.dumps(rows, indent=1))
    return rows


if __name__ == "__main__":
    period = sys.argv[1] if len(sys.argv) > 1 else "valid"
    run(period, sys.argv[2:] or None)
