"""Variant E: tight-system filter. A few trader rules, no model.
Buy SIZE MW for HORIZON h after an unplanned outage if it is big, the system is tight,
and the held half-hours fall in the chosen time window; optionally skip fuels that did not move prices in 2021-22.
Grid (<=50 combos) fit on 2021-22, picked on 2023 (simplest rule within 10% of best), val 2024 scored once."""
import sys, os, json, itertools, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness")
from feats import event_features, D
from evaluate import score, event_targets

SIZE, HORIZON = 25.0, 6.0
BASE_EXCLUDE_TYPES = {"Consumption unavailability"}   # lost demand is bearish, not a supply shock
PARAMS_FILE = os.path.join(HERE, "chosen_params.json")
TIGHT = {"none": lambda f: np.ones(len(f), bool),
         "m<3000": lambda f: f.margin_min < 3000,
         "m<5000": lambda f: f.margin_min < 5000,
         "nd>22000": lambda f: f.nd_max > 22000,
         "m<5000&nd>22000": lambda f: (f.margin_min < 5000) & (f.nd_max > 22000)}
WINDOW = {"any": lambda f: np.ones(len(f), bool),
          "peak|wkday": lambda f: f.has_peak | f.has_wkday,
          "peak": lambda f: f.has_peak}

def signal(f, p):
    m = (f.n_hh > 0) & f.lag_ok & ~f.eventType.isin(BASE_EXCLUDE_TYPES) & (f.lost_mw >= p["lost_mw"])
    m &= np.asarray(TIGHT[p["tight"]](f), bool) & np.asarray(WINDOW[p["window"]](f), bool)
    if p.get("exclude_fuels"):
        m &= ~f.fuelType.isin(p["exclude_fuels"])
    return m

def make_trades(events_df, params=None):
    if params is None:
        params = json.load(open(PARAMS_FILE))
    f = event_features(events_df, HORIZON)
    f = f[signal(f, params)]
    return pd.DataFrame({"mrid": f.mrid.values, "size_mw": SIZE, "horizon_h": HORIZON})

def complexity(p):
    return (p["lost_mw"] > 100) + (p["tight"] != "none") + ("&" in p["tight"]) + (p["window"] != "any") + bool(p.get("exclude_fuels"))

if __name__ == "__main__":
    ev = pd.read_parquet(D + "events.parquet")
    tr = ev[(ev.publishTime >= "2021-01-01") & (ev.publishTime < "2024-01-01")]
    fit, tune = tr[tr.publishTime < "2023-01-01"], tr[tr.publishTime >= "2023-01-01"]
    # fuels that did not move prices in 2021-22 (big outages, n>=30, mean edge <= 0)
    ff = event_features(fit, HORIZON).join(event_targets(HORIZON)[["target_gbp_mwh"]], on="mrid")
    ff = ff[(ff.n_hh > 0) & ff.lag_ok & (ff.lost_mw >= 100)]
    fs = ff.groupby("fuelType").target_gbp_mwh.agg(["count", "mean"])
    bad_fuels = sorted(fs[(fs["count"] >= 30) & (fs["mean"] <= 0)].index)
    print("fuel stats 2021-22 (lost>=100):\n", fs.round(2), "\nexclude candidates:", bad_fuels)

    rows = []
    def run(p):
        r1 = score(make_trades(fit, p), "train"); r2 = score(make_trades(tune, p), "train")
        rows.append({**p, "exclude_fuels": ",".join(p.get("exclude_fuels", [])), "cx": complexity(p),
                     "pnl_2122": r1["pnl_gbp"], "n_2122": r1["trades"], "gpm_2122": r1.get("gbp_per_mwh"),
                     "pnl_23": r2["pnl_gbp"], "n_23": r2["trades"], "gpm_23": r2.get("gbp_per_mwh"), "sharpe_23": r2.get("sharpe_ann")})
    for l, t, w in itertools.product([100, 200, 500], TIGHT, WINDOW):
        run({"lost_mw": l, "tight": t, "window": w})
    g = pd.DataFrame(rows)
    top = g[g.pnl_2122 > 0].sort_values("pnl_2122", ascending=False).head(5)   # fuel toggle on 5 best by 2021-22
    for _, r in top.iterrows():
        run({"lost_mw": int(r.lost_mw), "tight": r.tight, "window": r.window, "exclude_fuels": bad_fuels})
    g = pd.DataFrame(rows); g.to_csv(os.path.join(HERE, "grid.csv"), index=False)
    print(f"{len(g)} combos\n", g.sort_values("pnl_23", ascending=False).head(15).to_string())

    ok = g[g.pnl_2122 > 0]
    best = ok.pnl_23.max()
    near = ok[ok.pnl_23 >= best - 0.10 * abs(best)].sort_values(["cx", "pnl_23"], ascending=[True, False])
    c = near.iloc[0]
    params = {"lost_mw": int(c.lost_mw), "tight": c.tight, "window": c.window,
              "exclude_fuels": c.exclude_fuels.split(",") if c.exclude_fuels else []}
    json.dump(params, open(PARAMS_FILE, "w"), indent=1)
    print("chosen:", params)

    t_tr = make_trades(tr); t_va = make_trades(ev[(ev.publishTime >= "2024-01-01") & (ev.publishTime < "2025-01-01")])
    t_tr.to_parquet(os.path.join(HERE, "trades_train.parquet")); t_va.to_parquet(os.path.join(HERE, "trades_val.parquet"))
    out = {"train_s0": score(t_tr, "train"), "train_s3": score(t_tr, "train", slippage=3.0),
           "val_s0": score(t_va, "val"), "val_s3": score(t_va, "val", slippage=3.0)}
    for k, v in out.items(): print(k, v)
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
