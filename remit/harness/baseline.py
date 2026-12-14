"""Shared baseline: 'fair' price of each half-hour from day-ahead information only.
Trained on 2021-2023, checked on 2024. Every variant's P&L is measured against this."""
import json, numpy as np, pandas as pd, lightgbm as lgb, sys
sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness")
from features import build_hh, D
F = ["wind_fc", "demand_fc", "net_demand_fc", "margin_fc", "sp", "dow", "month", "p_avg7", "p_avg30", "p_same_sp7"]
hh = build_hh()
tr = hh[(hh.t < "2024-01-01") & hh.mid.notna()]
import os, pickle
MF = __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness/baseline_model.pkl"
if os.path.exists(MF):
    m = pickle.load(open(MF, "rb"))  # frozen model trained on 2021-2023
else:
    m = lgb.LGBMRegressor(n_estimators=600, learning_rate=0.03, num_leaves=31, min_child_samples=50, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=0)
    # predict price relative to recent level so 2022 does not dominate
    m.fit(tr[F], tr.mid / tr.p_avg30)
    pickle.dump(m, open(MF, "wb"))
hh["baseline"] = m.predict(hh[F]) * hh.p_avg30
hh.to_parquet(D + "hh_features.parquet", index=False)
rep = {}
for name, s in {"train_2021_23": hh.t < "2024-01-01", "val_2024": (hh.t >= "2024-01-01") & (hh.t < "2025-01-01")}.items():
    x = hh[s].dropna(subset=["mid", "baseline"])
    rep[name] = {"MAE": round(float((x.mid - x.baseline).abs().mean()), 2), "naive_sameSP7_MAE": round(float((x.mid - x.p_same_sp7).abs().mean()), 2), "n": len(x)}
rep["missing_pct"] = {c: round(100 * float(hh[hh.t >= "2021-06-01"][c].isna().mean()), 2) for c in F}
print(json.dumps(rep, indent=1))
