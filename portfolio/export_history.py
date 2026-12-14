"""Collect the daily P&L of every live model into one table: portfolio/results/daily_history.csv.

One row per (UK day, model). Columns: day, model, pnl_gbp (after each strategy's own trading cost), mwh (energy
traded, used to apply an extra cost per MWh on the page), period (the strategy's own split label).

Sources (all are the strategies' own backtest outputs, nothing is refitted here except where noted):
  imbalance  linear_niv     portfolio/results/inputs/imbalance_linear_niv_{valid,test}.parquet
                            = imbalance/harness.py output (walk-forward, monthly refit) re-run with SIP - MID rounded
                            to 4 dp in imbalance/features.py, so SIP == MID half-hours score exactly zero. The
                            committed imbalance results still have ~1e-14 float noise on those rows (validation
                            £9,847 there, £5,109 corrected; test £19,911 there, £19,733 corrected).
  remit      E, I           remit/results/trades_{E,I}_val.csv, trades_E_test.csv        (parameters fixed on 2021-23)
                            I on Jan 2025 - Nov 2026 was never run in the REMIT thread; portfolio/remit_I_test.py
                            runs it once (best-case entry, shared scorer) -> portfolio/results/inputs/remit_I_test.csv
  weather    ridge_spread3  re-run here from weather-fade/day-ahead (needs its data/ folder: python live.py downloads it)
             ridge_limit3   walk-forward monthly refit, same scorer as swarm3.py

Run:  python portfolio/export_history.py
"""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "portfolio" / "results" / "daily_history.csv"
START, END = pd.Timestamp("2024-01-01"), pd.Timestamp("2026-11-30")   # END: last day all three backtests cover
UK = "Europe/London"


def imbalance() -> list[pd.DataFrame]:
    frames = []
    for part, label in (("valid", "validation"), ("test", "test")):
        t = pd.read_parquet(ROOT / f"portfolio/results/inputs/imbalance_linear_niv_{part}.parquet")
        t["day"] = t.start.dt.tz_convert(UK).dt.tz_localize(None).dt.normalize()
        t["mwh"] = t.pos.abs() * 0.5
        d = t.groupby("day").agg(pnl_gbp=("pnl", "sum"), mwh=("mwh", "sum")).reset_index()
        d["model"], d["period"] = "imbalance", label
        frames.append(d)
    return frames


def remit() -> list[pd.DataFrame]:
    frames = []
    for v in ("E", "I"):
        for part, label in (("val", "validation"), ("test", "test")):
            f = ROOT / (f"remit/results/trades_{v}_{part}.csv" if (v, part) != ("I", "test")
                        else "portfolio/results/inputs/remit_I_test.csv")
            t = pd.read_csv(f, parse_dates=["entry"])
            t["day"] = t.entry.dt.tz_convert(UK).dt.tz_localize(None).dt.normalize()
            d = t.groupby("day").agg(pnl_gbp=("pnl", "sum"), mwh=("mwh", "sum")).reset_index()
            # every calendar day of the period is a day the strategy was running, so fill zero days
            a, b = {"val": ("2024-01-01", "2024-12-31"), "test": ("2025-01-01", "2026-11-30")}[part]
            d = d.set_index("day").reindex(pd.date_range(a, b), fill_value=0).rename_axis("day").reset_index()
            d["model"], d["period"] = f"remit_{v}", label
            frames.append(d)
    return frames


def weather() -> list[pd.DataFrame]:
    wd = ROOT / "weather-fade" / "day-ahead"
    sys.path.insert(0, str(wd))
    cwd = os.getcwd()
    os.chdir(wd)
    try:
        import features3, swarm
        df = features3.build()
        if "wind_pct" not in df:        # Open-Meteo extras are optional; the ridge models do not use them
            df["wind_pct"] = float("nan")
        frames = []
        for name in ("ridge_spread3", "ridge_limit3"):
            out = importlib.import_module(f"variants3.{name}").positions(df.copy())
            t = swarm.score(df, out)
            t["mwh"] = (t.position != 0) * 10.0
            d = t.groupby("delivery_day").agg(pnl_gbp=("pnl", "sum"), mwh=("mwh", "sum"), period=("period", "first"))
            d = d.rename_axis("day").reset_index()
            d["model"] = name
            frames.append(d)
            print(name, {p: round(g.pnl_gbp.sum()) for p, g in d.groupby("period")})
        return frames
    finally:
        os.chdir(cwd)


def main():
    frames = imbalance() + remit() + weather()
    h = pd.concat(frames, ignore_index=True)
    h = h[(h.day >= START) & (h.day <= END)]
    h["day"] = h.day.dt.strftime("%Y-%m-%d")
    h = h[["day", "model", "pnl_gbp", "mwh", "period"]].sort_values(["model", "day"])
    h["pnl_gbp"] = h.pnl_gbp.round(2)
    h["mwh"] = h.mwh.round(2)
    h.to_csv(OUT, index=False)
    print(h.groupby(["model", "period"]).agg(days=("day", "count"), first=("day", "min"), last=("day", "max"),
                                             pnl=("pnl_gbp", "sum")).round(0))


if __name__ == "__main__":
    main()
