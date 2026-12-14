"""Forward-contract weather fade: weekly features, identical scoring for every variant, cut rule.

THE TRADE
Ofgem publishes, for each trading week X, the volume-weighted average price of GB quarterly forward
contracts (power £/MWh, gas p/therm). A variant decides at the end of week X-1 (Sunday), using only data
up to then, holds a position (-1..+1) through week X and is marked to market at week X+1's average:
    weekly P&L = position[X] × (F[X+1] − F[X])  −  |position[X] − position[X-1]| × cost / 2
Sizes: power 10 MW baseload for a quarter (21,840 MWh), gas 15,000 therms/day for a quarter (≈ same energy
as the gas burnt for 10 MW of power). Costs (round trip): power £1/MWh, gas 0.5 p/therm.

TIMING RULE for inputs on row X (all public by the Sunday before week X starts):
    fwd_*_lag1 = F[X-1] and older; spot, wind, temp = daily data up to the day before week X starts.
    Columns named next_* are targets for scoring only and must never be used as inputs.

Every variant in variants/ exposes NAME, THESIS and positions(df) -> DataFrame(index=df.index, columns
["power", "gas"]) with values in [-1, 1] (0 or NaN = flat). It may fit on train weeks or walk forward.

Cut rule: survive only if train P&L > 0, validation P&L > 0, validation Sharpe >= 0.5 and >= 10 active
validation weeks. Top 2 survivors by validation Sharpe run once on the hold-out (--final).
    python swarm.py            rank (hold-out never computed)
    python swarm.py --final    score top-2 survivors once on the hold-out, logged in results/holdout_used.json
"""
from __future__ import annotations

import importlib
import json
import pkgutil
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
import data
import variants

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)
TRAIN_END, VALID_END = pd.Timestamp("2023-12-31"), pd.Timestamp("2024-12-31")
POWER_MWH = 10 * 2184
GAS_THERMS = 15_000 * 91
COST = {"power": 1.0, "gas": 0.5}                      # £/MWh, p/therm round trip
GBP_PER_UNIT = {"power": POWER_MWH, "gas": GAS_THERMS / 100}
MIN_SHARPE, MIN_WEEKS, FINALISTS = 0.5, 10, 2


def seasonal_normal_temp(day: pd.Series) -> pd.Series:
    """A fixed seasonal shape (coldest mid-January, 12°C swing). Its level is re-centred on the past year only."""
    doy = day.dt.dayofyear
    return 10.0 - 6.0 * np.cos(2 * np.pi * (doy - 18) / 365.25)


def features() -> pd.DataFrame:
    f = data.load("forwards").rename(columns={"power": "fwd_power", "gas": "fwd_gas"}).set_index("week")
    daily = (data.load("spot").merge(data.load("wind"), on="day", how="outer")
             .merge(data.load("temp"), on="day", how="outer").sort_values("day").set_index("day"))
    raw = daily.temp - seasonal_normal_temp(daily.index.to_series())
    daily["temp_anom"] = raw - raw.shift(1).rolling(365, min_periods=300).mean()   # re-centre on the past year only
    daily["wind_anom"] = daily.wind_mw / daily.wind_mw.rolling(365, min_periods=300).mean() - 1   # capacity grows
    rows = []
    for wk in f.index:
        past = daily[daily.index < wk]                           # strictly before the week starts
        r = {"week": wk}
        for n in (7, 14, 28):
            p = past.tail(n)
            r[f"spot_{n}"] = p.spot.mean()
            r[f"wind_anom_{n}"] = p.wind_anom.mean()
            r[f"temp_anom_{n}"] = p.temp_anom.mean()
        r["spot_90"] = past.tail(90).spot.mean()
        rows.append(r)
    df = pd.DataFrame(rows).set_index("week").join(f)
    for p in ("power", "gas"):
        df[f"fwd_{p}_lag1"] = df[f"fwd_{p}"].shift(1)
        df[f"fwd_{p}_lag4"] = df[f"fwd_{p}"].shift(4)
        df[f"next_{p}"] = df[f"fwd_{p}"].shift(-1)                # scoring only
    df["gap_spot_fwd"] = df.spot_14 - df.fwd_power_lag1           # how far recent spot sits from the forward
    df["period"] = np.where(df.index <= TRAIN_END, "train", np.where(df.index <= VALID_END, "validation", "holdout"))
    df = df.dropna(subset=["wind_anom_28", "temp_anom_28", "fwd_power_lag4", "next_power"]).reset_index()
    return df


def score(df: pd.DataFrame, pos: pd.DataFrame) -> pd.DataFrame:
    t = df[["week", "period"]].copy()
    t["pnl"] = 0.0
    t["active"] = False
    for p in ("power", "gas"):
        x = pos[p].fillna(0).clip(-1, 1) if p in pos else pd.Series(0.0, index=df.index)
        move = (df[f"next_{p}"] - df[f"fwd_{p}"]) * x
        turnover = (x - x.shift(fill_value=0)).abs() * COST[p] / 2
        t[f"pnl_{p}"] = (move - turnover) * GBP_PER_UNIT[p]
        t["pnl"] += t[f"pnl_{p}"]
        t["active"] |= x != 0
    return t


def stats(t: pd.DataFrame) -> dict:
    w = t.pnl
    eq = w.cumsum()
    act = t[t.active]
    return {"pnl_gbp": round(float(w.sum()), 0), "active_weeks": int(len(act)), "weeks": int(len(t)),
            "hit_rate": round(float((act.pnl > 0).mean()), 3) if len(act) else 0.0,
            "sharpe": round(float(w.mean() / w.std() * np.sqrt(52)), 2) if w.std() > 0 else 0.0,
            "max_drawdown_gbp": round(float((eq - eq.cummax()).min()), 0) if len(eq) else 0.0,
            "pnl_power": round(float(t.pnl_power.sum()), 0), "pnl_gas": round(float(t.pnl_gas.sum()), 0)}


def main(final=False):
    df = features()
    rows, curves = [], {}
    for m in pkgutil.iter_modules(variants.__path__):
        mod = importlib.import_module(f"variants.{m.name}")
        if not hasattr(mod, "positions"):
            continue
        try:
            t = score(df, mod.positions(df.copy()))
        except Exception as e:
            rows.append({"name": getattr(mod, "NAME", m.name), "thesis": getattr(mod, "THESIS", ""), "status": "cut",
                         "reason": f"crashed: {e}"})
            continue
        r = {"name": mod.NAME, "thesis": mod.THESIS, "train": stats(t[t.period == "train"]),
             "validation": stats(t[t.period == "validation"]), "_t": t}
        v, reasons = r["validation"], []
        if r["train"]["pnl_gbp"] <= 0:
            reasons.append(f"lost £{-r['train']['pnl_gbp']:,.0f} in training")
        if v["pnl_gbp"] <= 0:
            reasons.append(f"lost £{-v['pnl_gbp']:,.0f} in validation")
        if v["sharpe"] < MIN_SHARPE:
            reasons.append(f"validation Sharpe {v['sharpe']:+.2f} below {MIN_SHARPE}")
        if v["active_weeks"] < MIN_WEEKS:
            reasons.append(f"only {v['active_weeks']} active weeks in validation")
        r["status"], r["reason"] = ("survivor", "passed the cut") if not reasons else ("cut", "; ".join(reasons))
        seen = t[t.period != "holdout"]
        curves[mod.NAME] = [[w.strftime("%Y-%m-%d"), round(float(x), 0)] for w, x in zip(seen.week, seen.pnl.cumsum())]
        rows.append(r)
    ranked = sorted([r for r in rows if "validation" in r], key=lambda r: -r["validation"]["sharpe"])
    survivors = [r for r in ranked if r["status"] == "survivor"]
    for r in survivors[FINALISTS:]:
        r["reason"] = "passed the cut but not top 2, so not sent to hold-out"
    if final:
        log = RESULTS / "holdout_used.json"
        used = json.loads(log.read_text()) if log.exists() else []
        for r in survivors[:FINALISTS]:
            r["holdout"] = stats(r["_t"][r["_t"].period == "holdout"])
            r["status"] = "finalist"
            used.append({"variant": r["name"], "at": pd.Timestamp.now(tz="UTC").isoformat()})
        log.write_text(json.dumps(used, indent=1))
    for r in rows:
        r.pop("_t", None)
    board = {"rule": f"Survive if train P&L > 0, validation P&L > 0, validation Sharpe >= {MIN_SHARPE} and >= {MIN_WEEKS} "
                     f"active weeks; top {FINALISTS} by validation Sharpe run once on the hold-out.",
             "periods": {"train": f"{df.week.min():%Y-%m-%d} to {TRAIN_END:%Y-%m-%d}", "validation": "2024",
                         "holdout": f"2025-01-01 to {df.week.max():%Y-%m-%d}"},
             "variants": ranked + [r for r in rows if "validation" not in r], "curves": curves}
    (RESULTS / "leaderboard.json").write_text(json.dumps(board, indent=1))
    for r in board["variants"]:
        v, tr = r.get("validation", {}), r.get("train", {})
        print(f"{r['name']:<26} {r['status']:<9} train £{tr.get('pnl_gbp', 0):>10,.0f}  val £{v.get('pnl_gbp', 0):>9,.0f} "
              f"Sharpe {v.get('sharpe', 0):+.2f} wks {v.get('active_weeks', 0):>3} | {r['reason']}")
    return board


if __name__ == "__main__":
    main(final="--final" in sys.argv)
