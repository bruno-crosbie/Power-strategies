"""Score one surviving variant's live paper trades (1 Dec 2026 onward). Run as a subprocess per variant
because each variant has its own feats/model modules."""
import json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
V = sys.argv[1]
sys.path.insert(0, str(ROOT / "variants" / V)); sys.path.insert(0, str(ROOT / "harness")); os.chdir(ROOT / "variants" / V)
import pandas as pd
from evaluate import score, D
from model import make_trades
ev = pd.read_parquet(D + "events.parquet"); ev = ev[ev.publishTime.notna() & (ev.publishTime >= "2026-12-01")]
t = make_trades(ev) if len(ev) else pd.DataFrame(columns=["mrid", "size_mw", "horizon_h"])
res = {}
for s in (0, 3):
    r, tr = score(t, "live", slippage=s, return_trades=True) if len(t) else ({"trades": 0, "pnl_gbp": 0}, pd.DataFrame())
    res[f"slip{s}"] = r
    if s == 0:
        if len(tr):
            tr = tr.merge(ev[["mrid", "publishTime", "affectedUnit", "fuelType", "lost_mw"]], on="mrid", how="left")
            hh = pd.read_parquet(D + "hh_features.parquet", columns=["t", "margin_fc", "net_demand_fc"]).drop_duplicates("t").set_index("t")
            tr["margin_fc"] = tr.entry.map(hh.margin_fc); tr["net_demand_fc"] = tr.entry.map(hh.net_demand_fc)
        tr.to_csv(ROOT / "results" / f"live_trades_{V}.csv", index=False)
json.dump(res, open(ROOT / "results" / f"live_summary_{V}.json", "w"), indent=1, default=float)
print(V, json.dumps(res, default=float))
