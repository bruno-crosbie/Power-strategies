"""Round-3 swarm: same scoring as swarm.py, richer inputs (features3.py), variants in variants3/,
plus a LUCK BAR.

Luck bar: after trying N strategies, the best validation Sharpe will look good by chance alone. Using the
"expected maximum Sharpe" of N skill-less strategies (Bailey & López de Prado's deflated Sharpe idea):
    bar = sqrt(1 / T) × ((1 − γ)·Φ⁻¹(1 − 1/N) + γ·Φ⁻¹(1 − 1/(N·e)))      γ = Euler–Mascheroni ≈ 0.5772
T = validation length in years, N = every variant tried on this day-ahead data so far (rounds 1-2 plus this one).
A variant above the bar is unlikely to be luck. Survivors below it still go to the hold-out (that is the
real test), but the leaderboard says plainly that their validation result could be chance.

Cut rule (unchanged): train P&L > 0, validation P&L > 0, validation Sharpe >= 0.5, >= 30 traded hours in
validation. Top 2 survivors by validation Sharpe run once on the hold-out (Jul 2026 onward): --final.
"""
from __future__ import annotations

import importlib
import json
import math
import pkgutil
import sys
import warnings
from statistics import NormalDist

import pandas as pd

warnings.filterwarnings("ignore")

import backtest as B
import config as C
import features3
import swarm
import variants3

PREVIOUS_TRIALS = 8                     # round-2 day-ahead variants
LEADERBOARD = C.RESULTS / "leaderboard3.json"
HOLDOUT_LOG = C.RESULTS / "holdout_used.json"


def luck_bar(n_trials: int, years: float) -> float:
    g, z = 0.5772156649, NormalDist().inv_cdf
    n = max(n_trials, 2)
    return math.sqrt(1 / years) * ((1 - g) * z(1 - 1 / n) + g * z(1 - 1 / (n * math.e)))


def main(final=False):
    df = features3.build()
    mods = [importlib.import_module(f"variants3.{m.name}") for m in pkgutil.iter_modules(variants3.__path__)]
    mods = [m for m in mods if hasattr(m, "positions")]
    valid_days = df.loc[B.period(df.delivery_day) == "validation", "delivery_day"]
    years = (valid_days.max() - valid_days.min()).days / 365.25
    bar = luck_bar(PREVIOUS_TRIALS + len(mods), years)
    rows = []
    for mod in mods:
        try:
            out = mod.positions(df.copy())
        except Exception as e:
            rows.append({"name": getattr(mod, "NAME", mod.__name__), "thesis": getattr(mod, "THESIS", ""),
                         "status": "cut", "reason": f"crashed: {e}"})
            continue
        t = swarm.score(df, out)
        seen = t[t.period != "holdout"]
        r = {"name": mod.NAME, "thesis": mod.THESIS, "train": B.stats(seen[seen.period == "train"]),
             "validation": B.stats(seen[seen.period == "validation"]),
             "validation_cost5": B.stats(swarm.score(df, out, C.COST_STRESS_GBP_MWH).query("period == 'validation'")),
             "_t": t}
        v, reasons = r["validation"], []
        if r["train"]["pnl_gbp"] <= 0:
            reasons.append(f"lost £{-r['train']['pnl_gbp']:,.0f} in training")
        if v["pnl_gbp"] <= 0:
            reasons.append(f"lost £{-v['pnl_gbp']:,.0f} in validation")
        if v["sharpe"] < swarm.MIN_VALID_SHARPE:
            reasons.append(f"validation Sharpe {v['sharpe']:+.2f} below {swarm.MIN_VALID_SHARPE}")
        if v["trades"] < swarm.MIN_VALID_TRADES:
            reasons.append(f"only {v['trades']} hours traded in validation")
        if reasons:
            r["status"], r["reason"] = "cut", "; ".join(reasons)
        else:
            r["status"] = "survivor"
            r["reason"] = ("passed the cut and exceeds the luck bar" if v["sharpe"] >= bar
                           else f"passed the cut, but validation Sharpe is below the luck bar ({bar:.2f}), so consistent with chance")
        rows.append(r)
    ranked = sorted([r for r in rows if "validation" in r], key=lambda r: -r["validation"]["sharpe"])
    survivors = [r for r in ranked if r["status"] == "survivor"]
    for r in survivors[swarm.FINALISTS:]:
        r["reason"] += "; not top 2, so not sent to hold-out"
    if final:
        used = json.loads(HOLDOUT_LOG.read_text()) if HOLDOUT_LOG.exists() else []
        for r in survivors[:swarm.FINALISTS]:
            r["holdout"] = B.stats(r["_t"][r["_t"].period == "holdout"])
            r["holdout_cost5"] = B.stats(swarm.score(df, importlib.import_module(f"variants3.{r['name']}").positions(df.copy()),
                                                     C.COST_STRESS_GBP_MWH).query("period == 'holdout'"))
            r["status"] = "finalist"
            used.append({"variant": f"round3/{r['name']}", "at": pd.Timestamp.now(tz="UTC").isoformat()})
        HOLDOUT_LOG.write_text(json.dumps(used, indent=1))
    curves = {r["name"]: [[d.strftime("%Y-%m-%d"), round(float(x))] for d, x in
                          r["_t"][r["_t"].period != "holdout"].groupby("delivery_day").pnl.sum().cumsum().items()]
              for r in ranked}
    for r in rows:
        r.pop("_t", None)
    board = {"rule": f"Survive if train P&L > 0, validation P&L > 0, validation Sharpe >= {swarm.MIN_VALID_SHARPE}, "
                     f">= {swarm.MIN_VALID_TRADES} hours; top {swarm.FINALISTS} run once on the hold-out.",
             "luck_bar": round(bar, 2), "trials": PREVIOUS_TRIALS + len(mods), "validation_years": round(years, 2),
             "periods": {"train": f"{df.delivery_day.min():%Y-%m-%d} to {C.TRAIN_END}",
                         "validation": f"to {C.VALID_END}", "holdout": f"after {C.VALID_END}"},
             "variants": ranked + [r for r in rows if "validation" not in r], "curves": curves}
    LEADERBOARD.write_text(json.dumps(board, indent=1))
    print(f"luck bar {bar:.2f} (N={PREVIOUS_TRIALS + len(mods)}, T={years:.2f}y)")
    for r in board["variants"]:
        v, tr = r.get("validation", {}), r.get("train", {})
        print(f"{r['name']:<26} {r['status']:<9} train £{tr.get('pnl_gbp', 0):>10,.0f} Sh {tr.get('sharpe', 0):+.2f} | "
              f"val £{v.get('pnl_gbp', 0):>9,.0f} Sh {v.get('sharpe', 0):+.2f} h {v.get('trades', 0):>5} | {r['reason']}"
              + (f" | HOLDOUT £{r['holdout']['pnl_gbp']:,.0f} Sh {r['holdout']['sharpe']:+.2f}" if "holdout" in r else ""))
    return board


if __name__ == "__main__":
    main(final="--final" in sys.argv)
