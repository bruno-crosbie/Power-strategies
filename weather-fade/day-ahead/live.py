"""Daily paper trading for the round-3 weather fade finalists (ridge_spread3, ridge_limit3).

Each run:
  1. Downloads prices (day-ahead, intraday, imbalance, metered wind), Elexon's published wind and demand
     forecasts, and the ONS gas price.
  2. Builds features3 rows. Every input is the version public by 09:00 UK on D-1 (enforced by publish
     times in the data, not by when this job runs), so a late run cannot peek.
  3. For every delivery day from LIVE_START not yet in the ledger, and for which the day-ahead auction
     result is out, records each model's position per hour (10 MW), with the decision inputs' timestamp.
     Models are refitted walk-forward exactly as in the backtest (monthly, on earlier days only).
  4. Settles any recorded hour whose intraday index (MID) is now published: P&L = position × (MID − DA)
     × 10 MW − £3/MWh × 10 MW.
  5. Rebuilds docs/weather-fade-day-ahead.html with the live section.
Ledger: results/live/trades.csv (one row per model × delivery hour). Nothing is ever rewritten once recorded,
apart from filling in the settlement columns.
"""
from __future__ import annotations

import importlib
import json
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

import config as C
import data
import data3
import features3

MODELS = ["ridge_spread3", "ridge_limit3"]
LIVE_START = pd.Timestamp("2026-12-15")          # first delivery day traded live
LIVE = C.RESULTS / "live"
LIVE.mkdir(exist_ok=True)
LEDGER = LIVE / "trades.csv"
COLS = ["model", "delivery_day", "hour", "hour_uk", "position", "da", "decided_at_utc", "inputs_cutoff_uk",
        "mid", "pnl_gbp", "settled_at_utc"]


def download():
    for fn in (data.day_ahead_prices, data.intraday_prices, data.imbalance_prices, data.metered_wind,
               data3.gas_sap, data3.elexon_forecasts):
        fn()


def decide(df: pd.DataFrame, ledger: pd.DataFrame) -> pd.DataFrame:
    now = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%MZ")
    new = []
    todo = df[df.delivery_day >= LIVE_START]
    for name in MODELS:
        done = set(ledger.loc[ledger.model == name, "delivery_day"].astype(str))
        days = [d for d in todo.delivery_day.unique() if pd.Timestamp(d).strftime("%Y-%m-%d") not in done]
        if not days:
            continue
        out = importlib.import_module(f"variants3.{name}").positions(df.copy())
        rows = todo[todo.delivery_day.isin(days)]
        for d, g in rows.groupby("delivery_day"):
            if len(g) < 23:                                   # wait until the full auction result is out
                continue
            for i, r in g.iterrows():
                new.append({"model": name, "delivery_day": f"{d:%Y-%m-%d}", "hour": r.hour.isoformat(),
                            "hour_uk": int(r.hour_uk), "position": int(out.loc[i, "position"]),
                            "da": round(float(r.da), 2), "decided_at_utc": now,
                            "inputs_cutoff_uk": f"{d - pd.Timedelta(days=1):%Y-%m-%d} 09:00"})
    return pd.concat([ledger, pd.DataFrame(new, columns=COLS)], ignore_index=True) if new else ledger


def settle(ledger: pd.DataFrame) -> pd.DataFrame:
    mid = data.load("mid").set_index("hour").mid
    mid.index = mid.index.map(lambda t: t.isoformat())
    open_ = ledger.mid.isna() & ledger.hour.isin(mid.index)
    now = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%MZ")
    ledger.loc[open_, "mid"] = ledger.loc[open_, "hour"].map(mid).round(2)
    pos = ledger.loc[open_, "position"].astype(float)
    ledger.loc[open_, "pnl_gbp"] = np.where(pos != 0, pos * (ledger.loc[open_, "mid"] - ledger.loc[open_, "da"]) * C.POSITION_MW
                                            - C.COST_GBP_MWH * C.POSITION_MW, 0.0).round(2)
    ledger.loc[open_, "settled_at_utc"] = now
    return ledger


def summary(ledger: pd.DataFrame) -> dict:
    out = {"live_start": f"{LIVE_START:%Y-%m-%d}", "updated_utc": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M"),
           "models": {}}
    for name in MODELS:
        g = ledger[ledger.model == name]
        s = g[g.pnl_gbp.notna()]
        traded = s[s.position != 0]
        daily = s.groupby("delivery_day").pnl_gbp.sum()
        nxt = g[g.pnl_gbp.isna() & (g.position != 0)]
        out["models"][name] = {
            "pnl_gbp": round(float(s.pnl_gbp.sum()), 0), "hours_traded": int(len(traded)),
            "days_settled": int(s.delivery_day.nunique()),
            "hit_rate": round(float((traded.pnl_gbp > 0).mean()), 3) if len(traded) else None,
            "equity": [[d, round(float(x))] for d, x in daily.cumsum().items()],
            "open_positions": [{"hour_uk": f"{r.delivery_day} {int(r.hour_uk):02d}:00", "side": "sell" if r.position < 0 else "buy",
                                "da": r.da} for r in nxt.itertuples()][:48],
        }
    return out


def main():
    if "--no-download" not in sys.argv:
        download()
    df = features3.build()
    text = {"model": "object", "delivery_day": "object", "hour": "object", "decided_at_utc": "object",
            "inputs_cutoff_uk": "object", "settled_at_utc": "object"}
    ledger = pd.read_csv(LEDGER, dtype=text) if LEDGER.exists() else pd.DataFrame(columns=COLS)
    ledger = ledger.astype(text)            # empty settlement columns must stay text, not float
    ledger = settle(decide(df, ledger))
    ledger.to_csv(LEDGER, index=False)
    s = summary(ledger)
    (LIVE / "summary.json").write_text(json.dumps(s, indent=1))
    import dashboard
    dashboard.write(json.loads((C.RESULTS / "baseline.json").read_text()))
    for name, m in s["models"].items():
        print(f"{name:<15} live P&L £{m['pnl_gbp']:,.0f} over {m['days_settled']} settled days, "
              f"{m['hours_traded']} hours traded, {len(m['open_positions'])} open")


if __name__ == "__main__":
    main()
