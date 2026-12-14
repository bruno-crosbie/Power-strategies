"""Swarm: score competing weather-fade variants the same way, cut the losers, keep the best.

Every variant is a module in variants/ exposing
    NAME         short id, e.g. "ridge_spread"
    THESIS       one sentence a trader would say
    positions(df) -> pd.DataFrame with the same index as df and columns
        position  -1, 0 or +1 for each delivery hour (sized by POSITION_MW here)
        entry     price we get in at (£/MWh)
        exit      price we get out at (£/MWh)
df is features.build() output for ALL periods. A variant may only use, for each hour, information
public before its own decision time, and may fit parameters on the train period or walk-forward on past data.

Scoring (identical for all): P&L = position × (exit − entry) × MW − cost × MW, daily loss limit applied.
    python swarm.py              rank on train + validation, apply the cut rule  (hold-out never computed)
    python swarm.py --final      also score SURVIVORS once on the hold-out, and record that it was used
Cut rule: a variant survives only if train P&L > 0, validation P&L > 0, validation Sharpe >= 0.5 and >= 30
traded hours in validation. (The train condition was added after the first scoring round, when both validation
"winners" turned out to lose money in training: an edge that only shows up in one period is treated as luck.) The top 2 survivors by validation Sharpe go to the hold-out.
"""
from __future__ import annotations

import importlib
import json
import pkgutil
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

import backtest as B
import config as C
import features
import variants

MIN_VALID_SHARPE, MIN_VALID_TRADES, FINALISTS = 0.5, 30, 2
LEADERBOARD = C.RESULTS / "leaderboard.json"
HOLDOUT_LOG = C.RESULTS / "holdout_used.json"


def score(df: pd.DataFrame, out: pd.DataFrame, cost=C.COST_GBP_MWH) -> pd.DataFrame:
    t = df[["hour", "delivery_day", "hour_uk", "wind_pct"]].copy()
    t["position"] = out["position"].fillna(0).astype(int).clip(-1, 1)
    t["entry"], t["exit"] = out["entry"], out["exit"]
    t = t[(t.position == 0) | (t.entry.notna() & t.exit.notna())].copy()
    t["pnl"] = np.where(t.position != 0, t.position * (t.exit - t.entry) * C.POSITION_MW - cost * C.POSITION_MW, 0.0)
    t.loc[~B.apply_loss_limit(t), ["position", "pnl"]] = 0
    t["period"] = B.period(t.delivery_day)
    return t


def load_variants():
    mods = []
    for m in pkgutil.iter_modules(variants.__path__):
        mod = importlib.import_module(f"variants.{m.name}")
        if hasattr(mod, "positions"):
            mods.append(mod)
    return mods


def main(final=False):
    df = features.build()
    rows, curves = [], {}
    for mod in load_variants():
        try:
            out = mod.positions(df.copy())
        except Exception as e:                          # a broken variant is cut, not fatal
            rows.append({"name": getattr(mod, "NAME", mod.__name__), "thesis": getattr(mod, "THESIS", ""),
                         "status": "cut", "reason": f"crashed: {e}"})
            continue
        t = score(df, out)
        seen = t[t.period != "holdout"]
        r = {"name": mod.NAME, "thesis": mod.THESIS,
             "train": B.stats(seen[seen.period == "train"]), "validation": B.stats(seen[seen.period == "validation"]),
             "validation_cost5": B.stats(score(df, out, C.COST_STRESS_GBP_MWH).query("period == 'validation'"))}
        v = r["validation"]
        reasons = []
        if r["train"]["pnl_gbp"] <= 0:
            reasons.append(f"lost £{-r['train']['pnl_gbp']:,.0f} in training")
        if v["pnl_gbp"] <= 0:
            reasons.append(f"lost £{-v['pnl_gbp']:,.0f} in validation")
        if v["sharpe"] < MIN_VALID_SHARPE:
            reasons.append(f"validation Sharpe {v['sharpe']:+.2f} below {MIN_VALID_SHARPE}")
        if v["trades"] < MIN_VALID_TRADES:
            reasons.append(f"only {v['trades']} hours traded in validation")
        r["status"], r["reason"] = ("survivor", "passed the cut") if not reasons else ("cut", "; ".join(reasons))
        r["_t"] = t
        rows.append(r)
        daily = seen.groupby("delivery_day").pnl.sum().cumsum()
        curves[mod.NAME] = [[d.strftime("%Y-%m-%d"), round(float(x), 0)] for d, x in daily.items()]

    ranked = sorted([r for r in rows if "validation" in r], key=lambda r: -r["validation"]["sharpe"])
    survivors = [r for r in ranked if r["status"] == "survivor"]
    for r in survivors[FINALISTS:]:
        r["status"], r["reason"] = "survivor", "passed the cut but not top 2, so not sent to hold-out"
    if final:
        used = json.loads(HOLDOUT_LOG.read_text()) if HOLDOUT_LOG.exists() else []
        for r in survivors[:FINALISTS]:
            r["holdout"] = B.stats(r["_t"][r["_t"].period == "holdout"])
            r["status"] = "finalist"
            used.append({"variant": r["name"], "at": pd.Timestamp.now(tz="UTC").isoformat()})
        HOLDOUT_LOG.write_text(json.dumps(used, indent=1))
    for r in rows:
        r.pop("_t", None)
    board = {"rule": f"Survive if train P&L > 0, validation P&L > 0, Sharpe >= {MIN_VALID_SHARPE}, >= {MIN_VALID_TRADES} hours; "
                     f"top {FINALISTS} by validation Sharpe run once on the hold-out.",
             "variants": ranked + [r for r in rows if "validation" not in r], "curves": curves}
    LEADERBOARD.write_text(json.dumps(board, indent=1))
    for r in board["variants"]:
        v = r.get("validation", {})
        print(f"{r['name']:<28} {r['status']:<9} val P&L £{v.get('pnl_gbp', 0):>9,.0f}  "
              f"Sharpe {v.get('sharpe', 0):+.2f}  hours {v.get('trades', 0):>5}  | {r['reason']}")
    return board


if __name__ == "__main__":
    main(final="--final" in sys.argv)
