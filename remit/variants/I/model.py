"""Variant I: robust outage-only ML.
A heavily regularised model (shallow LightGBM or ridge) predicts the edge (MID - baseline, GBP/MWh) a long trade
would earn after an unplanned REMIT outage, using ONLY outage features (size, fuel, fraction of unit lost, publish lag,
duration, capacity already out from de-duplicated latest-revision REMIT state) and day-ahead tightness features
(margin_fc, net demand, wind vs its trailing normal, time of day). No prices, no baseline, no price history.

Selection: year-by-year walk-forward inside 2021-23 (fit 2021 -> test 2022, fit 2021-22 -> test 2023). The trade cutoff
is a quantile of the model's own training-period predictions (fixed number at fit time). A config is only eligible if its
P&L after costs is positive in BOTH folds at the cutoff AND at the neighbouring cutoffs (a plateau); among those, pick the
best neighbour-smoothed worst-fold GBP/MWh at slippage 3 (stable, not maximal). Refit on 2021-23, val 2024 scored once.
Run with --folds-only to do the walk-forward without touching 2024."""
import sys, os, json, pickle, itertools, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness")
from feats import event_features, FEATURES as ALL_FEATURES, D
FEATURES = [c for c in ALL_FEATURES if c not in ("out_all", "out_unpl")]   # raw levels drift with REMIT coverage; use the de-trended versions
from evaluate import score, event_targets
from fastscore import fast_score
import lightgbm as lgb
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer

SIZE = 25.0
CLIP = 60.0                       # winsorise target (GBP/MWh) so 2022 spikes do not dominate
STATE = os.path.join(HERE, "state.pkl")
QS = [0.80, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99]   # trade the top q-quantile of predictions (cutoffs fixed on the training years)
NUM = [c for c in FEATURES if c != "fuel_code"]

def new_model(kind):
    if kind == "lgb":
        return lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=4, max_depth=2, min_child_samples=400,
                                 subsample=0.7, subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1, random_state=0)
    pre = ColumnTransformer([("num", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), NUM),
                             ("fuel", OneHotEncoder(handle_unknown="ignore"), ["fuel_code"])])
    return make_pipeline(pre, Ridge(alpha=3000.0))

def usable(f, min_lost=0):
    return (f.n_hh > 0) & f.lag_ok & (f.lost_mw > min_lost)

def fit(f, kind, demean, min_lost=0):
    f = f[usable(f, min_lost) & f.target_gbp_mwh.notna()]
    y = f.target_gbp_mwh.clip(-CLIP, CLIP)
    if demean:   # remove each year's average edge so the model only learns what distinguishes outages, not baseline bias
        y = y - y.groupby(f.publishTime.dt.year).transform("mean")
    m = new_model(kind); m.fit(f[FEATURES], y.values)
    m.train_pred_ = m.predict(f[FEATURES])   # used to turn a quantile into a fixed prediction cutoff
    return m

def trades_from(f, m, p):
    f = f[usable(f, p["min_lost"])]
    pr = m.predict(f[FEATURES])
    hi = np.quantile(m.train_pred_, p["q"]); lo = np.quantile(m.train_pred_, 1 - p["q"])
    side = np.where(pr >= hi, 1.0, np.where(p["short"] & (pr <= lo), -1.0, 0.0))
    t = pd.DataFrame({"mrid": f.mrid.values, "size_mw": SIZE * side, "horizon_h": p["H"], "pred": pr})
    return t[t.size_mw != 0].reset_index(drop=True)

_ft_cache = {}
def make_trades(events_df, state=None):
    """Live/test entry point: events_df in events.parquet format -> trades (mrid, size_mw, horizon_h)."""
    if state is None:
        state = pickle.load(open(STATE, "rb"))
    p = state["params"]
    f = event_features(events_df, p["H"])
    return trades_from(f, state["model"], p)[["mrid", "size_mw", "horizon_h"]]

if __name__ == "__main__":
    ev = pd.read_parquet(D + "events.parquet")
    ev = ev[ev.publishTime.notna()]
    tr = ev[(ev.publishTime >= "2021-01-01") & (ev.publishTime < "2024-01-01")]
    va = ev[(ev.publishTime >= "2024-01-01") & (ev.publishTime < "2025-01-01")]
    F = {H: event_features(tr, H).join(event_targets(H)[["target_gbp_mwh"]], on="mrid") for H in (1.5, 3.0, 6.0)}
    yr = {H: F[H].publishTime.dt.year for H in F}
    folds = [((2021,), 2022), ((2021, 2022), 2023)]

    rows = []; ic_rows = []
    demean = True
    for kind, H, min_lost in itertools.product(["lgb", "ridge"], [1.5, 3.0, 6.0], [0, 100]):
        preds = {}
        for k, (fy, ty) in enumerate(folds):
            fa = F[H][yr[H].isin(fy)]; fb = F[H][yr[H] == ty]
            m = fit(fa, kind, demean, min_lost)
            u = fb[usable(fb, min_lost) & fb.target_gbp_mwh.notna()]
            pr = m.predict(u[FEATURES])
            ic = pd.Series(pr).corr(pd.Series(u.target_gbp_mwh.values), method="spearman")
            top = u.target_gbp_mwh.values[pr >= np.quantile(pr, 0.9)].mean()
            ic_rows.append({"kind": kind, "H": H, "min_lost": min_lost, "test": ty, "spearman": round(ic, 3),
                            "top10_target": round(top, 2), "all_target": round(u.target_gbp_mwh.mean(), 2)})
            preds[k] = (fb, m)
        for q, short in itertools.product(QS, [False, True]):
            p = {"kind": kind, "H": H, "demean": demean, "min_lost": min_lost, "q": q, "short": short}
            row = dict(p)
            for k, (fy, ty) in enumerate(folds):
                fb, m = preds[k]
                t = trades_from(fb, m, p)
                for s in (0.0, 3.0):
                    r = fast_score(t, "2021-01-01", "2024-01-01", slippage=s)
                    row[f"n_{ty}"] = r["trades"]; row[f"pnl_{ty}_s{int(s)}"] = r["pnl_gbp"]; row[f"gpm_{ty}_s{int(s)}"] = r.get("gbp_per_mwh", 0.0)
            rows.append(row)
        print("done", kind, H, min_lost, flush=True)
    ic = pd.DataFrame(ic_rows); print(ic.to_string())
    g = pd.DataFrame(rows)
    for s_ in ("s0", "s3"):
        g[f"min_gpm_{s_}"] = g[[f"gpm_2022_{s_}", f"gpm_2023_{s_}"]].min(axis=1)
    g["both_pos_s0"] = (g.pnl_2022_s0 > 0) & (g.pnl_2023_s0 > 0)
    g["both_pos_s3"] = (g.pnl_2022_s3 > 0) & (g.pnl_2023_s3 > 0)
    # stability: worst-fold GBP/MWh, also taking the worst of the neighbouring quantile cutoffs (a plateau, not a spike)
    key = ["kind", "H", "min_lost", "short"]
    g = g.sort_values(key + ["q"])
    for s_ in ("s0", "s3"):
        g[f"stable_{s_}"] = g.groupby(key)[f"min_gpm_{s_}"].transform(lambda s: pd.concat([s, s.shift(1), s.shift(-1)], axis=1).min(axis=1))
    g["min_n"] = g[["n_2022", "n_2023"]].min(axis=1)
    g.to_csv(os.path.join(HERE, "walkforward_grid.csv"), index=False)
    # Eligible: positive (after GBP 2 cost) in BOTH folds at this cutoff AND its neighbours, >= 50 trades in each fold.
    # Among eligible, prefer the best neighbour-smoothed worst-fold result at slippage 3, then at slippage 0.
    ok = g[(g.stable_s0 > 0) & (g.min_n >= 50)].sort_values(["stable_s3", "stable_s0"], ascending=False)
    print(ok.head(15).to_string())
    if ok.empty:
        print("NO config positive in both folds -> variant trades nothing")
        params = None
    else:
        c = ok.iloc[0]
        params = {"kind": c.kind, "H": float(c.H), "demean": bool(c.demean), "min_lost": int(c.min_lost), "q": float(c.q), "short": bool(c.short)}
        print("fold results of chosen:", c[["n_2022", "gpm_2022_s0", "gpm_2022_s3", "pnl_2022_s3", "n_2023", "gpm_2023_s0", "gpm_2023_s3", "pnl_2023_s3"]].to_dict())
    print("chosen:", params)
    json.dump(params, open(os.path.join(HERE, "chosen_params.json"), "w"), indent=1)
    if "--folds-only" in sys.argv: sys.exit(0)

    if params is not None:
        m = fit(F[params["H"]], params["kind"], params["demean"], params["min_lost"])
        state = {"model": m, "params": params}
        pickle.dump(state, open(STATE, "wb"))
        if params["kind"] == "lgb":
            imp = pd.Series(m.booster_.feature_importance("gain"), index=FEATURES).sort_values(ascending=False)
            print("gain importance:\n", (imp / imp.sum()).round(3).to_string())
            import shap
            fu = F[params["H"]][usable(F[params["H"]], params["min_lost"])]
            sv = shap.TreeExplainer(m).shap_values(fu[FEATURES])
            print("mean |SHAP|:\n", pd.Series(np.abs(sv).mean(0), index=FEATURES).sort_values(ascending=False).round(2).to_string())
        else:
            rg = m[-1]; names = m[0].get_feature_names_out()
            print("ridge coefs (std units):\n", pd.Series(rg.coef_, index=names).sort_values().round(3).to_string())
        t_tr = make_trades(tr, state); t_va = make_trades(va, state)
    else:
        t_tr = pd.DataFrame(columns=["mrid", "size_mw", "horizon_h"]); t_va = t_tr.copy()
    t_tr.to_parquet(os.path.join(HERE, "trades_train.parquet")); t_va.to_parquet(os.path.join(HERE, "trades_val.parquet"))
    out = {"params": params, "train_s0": score(t_tr, "train"), "train_s3": score(t_tr, "train", slippage=3.0),
           "val_s0": score(t_va, "val"), "val_s3": score(t_va, "val", slippage=3.0)}
    for k, v in out.items(): print(k, v)
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=str)
