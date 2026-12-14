"""Combined paper book: the five live models at the fixed weights in portfolio/results/weights.json.

Each run reads the live ledgers the strategy workflows already write, so no model is re-run here:
  imbalance/results/live_trades.csv                    (every 30 min)
  remit/results/live_trades_{E,I}.csv                  (every 3 h)
  weather-fade/day-ahead/results/live/trades.csv       (13:20 and 19:20 UTC)
It writes
  portfolio/results/live_daily.csv   one row per UK day and model: unweighted P&L, weight, weighted P&L
  docs/lab/data/portfolio.json       history + live data for the Portfolio tab of the lab
Weights were fixed before the live start and are not re-optimised on live data.

Run:  python portfolio/live.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "portfolio" / "results"
OUT_JSON = ROOT / "docs" / "lab" / "data" / "portfolio.json"
LIVE_START = pd.Timestamp("2026-12-15")
UK = "Europe/London"
MODELS = ["imbalance", "remit_E", "remit_I", "ridge_spread3", "ridge_limit3"]
LABEL = {"imbalance": "Imbalance · linear NIV", "remit_E": "REMIT · E tight-system", "remit_I": "REMIT · I outage ML",
         "ridge_spread3": "Weather fade · ridge spread", "ridge_limit3": "Weather fade · ridge limit"}
STRAT = {"imbalance": "imbalance", "remit_E": "remit", "remit_I": "remit", "ridge_spread3": "weather", "ridge_limit3": "weather"}


def _day(ts: pd.Series) -> pd.Series:
    return pd.to_datetime(ts, utc=True).dt.tz_convert(UK).dt.strftime("%Y-%m-%d")


def live_rows() -> pd.DataFrame:
    """Settled live P&L per UK day and model (unweighted, after each strategy's own cost)."""
    rows = []
    f = ROOT / "imbalance/results/live_trades.csv"
    if f.exists():
        t = pd.read_csv(f).dropna(subset=["pnl"])
        if len(t):
            t["day"], t["mwh"] = _day(t.start), t.pos.abs() * 0.5
            rows.append(t.assign(model="imbalance").groupby(["day", "model"], as_index=False).agg(pnl_gbp=("pnl", "sum"), mwh=("mwh", "sum")))
    for v in ("E", "I"):
        f = ROOT / f"remit/results/live_trades_{v}.csv"
        if f.exists():
            t = pd.read_csv(f)
            if len(t) and "pnl" in t:
                t = t.dropna(subset=["pnl"])
                t["day"] = _day(t.entry)
                rows.append(t.assign(model=f"remit_{v}").groupby(["day", "model"], as_index=False).agg(pnl_gbp=("pnl", "sum"), mwh=("mwh", "sum")))
    f = ROOT / "weather-fade/day-ahead/results/live/trades.csv"
    if f.exists():
        t = pd.read_csv(f).dropna(subset=["pnl_gbp"])
        if len(t):
            t["day"] = pd.to_datetime(t.delivery_day).dt.strftime("%Y-%m-%d")
            t["mwh"] = (t.position != 0) * 10.0
            rows.append(t.groupby(["day", "model"], as_index=False).agg(pnl_gbp=("pnl_gbp", "sum"), mwh=("mwh", "sum")))
    cols = ["day", "model", "pnl_gbp", "mwh"]
    live = pd.concat(rows, ignore_index=True)[cols] if rows else pd.DataFrame(columns=cols)
    return live[live.day >= LIVE_START.strftime("%Y-%m-%d")]


def main():
    W = json.loads((RES / "weights.json").read_text())
    w = W["weights"]
    live = live_rows()
    live["weight"] = live.model.map(w)
    live["weighted_pnl_gbp"] = (live.pnl_gbp * live.weight).round(2)
    live.sort_values(["day", "model"]).to_csv(RES / "live_daily.csv", index=False)

    h = pd.read_csv(RES / "daily_history.csv")
    days = sorted(h.day.unique())
    piv = lambda col: h.pivot_table(index="day", columns="model", values=col, aggfunc="sum").reindex(index=days, columns=MODELS)
    P, Q = piv("pnl_gbp"), piv("mwh")
    lv_days = sorted(live.day.unique())
    LP = live.pivot_table(index="day", columns="model", values="pnl_gbp", aggfunc="sum").reindex(index=lv_days, columns=MODELS)
    r = lambda x: None if pd.isna(x) else round(float(x), 1)
    data = {
        "generated_utc": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M"),
        "models": [{"id": m, "label": LABEL[m], "strategy": STRAT[m], "base": W["base_size"][m]} for m in MODELS],
        "days": days,
        "pnl": {m: [r(x) for x in P[m]] for m in MODELS},
        "mwh": {m: [r(x) for x in Q[m]] for m in MODELS},
        "settings": W["settings"], "weights": w, "fit_weights": W["fit_weights"], "published": {k: W[k] for k in ("optimised", "equal_1x", "walk_forward", "live_weights_backtest")},
        "live": {"start": LIVE_START.strftime("%Y-%m-%d"), "days": lv_days,
                 "pnl": {m: [0.0 if pd.isna(x) else round(float(x), 1) for x in LP[m]] for m in MODELS}},
    }
    OUT_JSON.write_text(json.dumps(data, separators=(",", ":")))
    tot = float(live.weighted_pnl_gbp.sum()) if len(live) else 0.0
    print(f"live days {len(lv_days)}, weighted P&L £{tot:,.0f} -> {OUT_JSON.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
