"""Re-score every swarm variant's 2024 trades on the frozen shared baseline and save the
leaderboard plus trade-level tables used by the dashboard (results/). Run once after the swarm."""
import json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
os.environ.setdefault("REMIT_HOME", str(ROOT))
sys.path.insert(0, str(ROOT / "harness"))
import numpy as np, pandas as pd
from evaluate import score, D
OUT = ROOT / "results"
V = {  # name, round, idea, status, reason
 "A": ("Rule of thumb", 1, "Ridge regression on MW lost x tightness", "Cut", "No trades in 2024: lower prices kept every predicted edge below the threshold"),
 "B": ("Boosted trees", 1, "Two-stage LightGBM on outage, tightness and price features", "Cut", "Sharpe 3.4 in-sample, -3.2 in 2024: fitted the baseline errors, not the outages"),
 "C": ("Lookup table", 1, "Average past impact by fuel, size and time of day", "Cut", "No bucket cleared its hurdle in 2024"),
 "D": ("Classifier", 1, "Calibrated LightGBM: chance the move beats costs", "Cut", "Confidence flipped in 2024: 0.5-0.6 picks hit only 7%"),
 "E": ("Tight-system filter", 1, "500 MW+ trip, margin < 5 GW, net demand > 22 GW, daytime: buy 25 MW for 6 h", "Kept", "Profitable in 2024; locked test broke even, live paper"),
 "F": ("Big single units", 2, "600 MW+ trip of one unit, fresh message, low margin", "Cut", "2021-23 profit came from one GBP 137k trade; lost in 2024"),
 "G": ("Early-return short", 2, "Short when a unit comes back sooner than announced (and long on extensions)", "Cut", "Early returns were already priced in; lost in 2024"),
 "H": ("System-price exit", 2, "Value outage trades at the imbalance price", "Cut", "Training edge came from 2021-22 price spikes; lost in 2024"),
 "I": ("Robust outage-only ML", 2, "Shallow trees on outage and tightness features only; trade top 5%: 25 MW for 1.5 h", "Kept", "Positive in 2022, 2023 walk-forward and 2024; live paper"),
}
ev = pd.read_parquet(D + "events.parquet")
hh = pd.read_parquet(D + "hh_features.parquet", columns=["t", "margin_fc", "net_demand_fc"]).set_index("t")
board = []
for k, (name, rnd, idea, status, why) in V.items():
    t = pd.read_parquet(ROOT / "variants" / k / "trades_val.parquet")
    price = "ssp" if k == "H" else "mid"
    r0 = score(t, "val", price=price); r3 = score(t, "val", slippage=3, price=price)
    board.append({"id": k, "name": name, "round": rnd, "idea": idea, "status": status, "why": why, "price": price,
                  "trades": r0["trades"], "pnl": r0["pnl_gbp"], "pnl_s3": r3["pnl_gbp"],
                  "gbp_mwh": r0.get("gbp_per_mwh", 0), "hit": r0.get("hit_rate", 0), "sharpe": r0.get("sharpe_ann", 0)})
def detail(k, period, trades):
    res = {s: score(trades, period, slippage=s) for s in (0, 3, 5)}
    _, tr = score(trades, period, return_trades=True)
    tr = tr.merge(ev[["mrid", "publishTime", "affectedUnit", "fuelType", "lost_mw"]], on="mrid", how="left")
    tr["margin_fc"] = tr.entry.map(hh.margin_fc); tr["net_demand_fc"] = tr.entry.map(hh.net_demand_fc)
    tr.to_csv(OUT / f"trades_{k}_{period}.csv", index=False)
    return res
sys.path.insert(0, str(ROOT / "variants" / "E"))
E_trades = pd.read_parquet(ROOT / "variants" / "E" / "trades_val.parquet")
import importlib; Em = importlib.import_module("model")
E_all = Em.make_trades(ev[ev.publishTime.notna()])
summary = {"E": {"val": detail("E", "val", E_all), "test": detail("E", "test", E_all)},
           "I": {"val": detail("I", "val", pd.read_parquet(ROOT / "variants" / "I" / "trades_val.parquet"))}}
json.dump({"board": board, "summary": summary, "periods": {"train": "2021-2023", "rank": "2024", "locked_test": "Jan 2025 - Nov 2026 (used once, by E)", "live": "from 1 Dec 2026"}},
          open(OUT / "backtest.json", "w"), indent=1, default=float)
print(pd.DataFrame(board)[["id", "name", "status", "trades", "pnl", "pnl_s3"]].to_string(index=False))
