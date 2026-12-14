"""Variant B: two-stage boosted trees. Stage 1 = shared baseline (harness). Stage 2 = LightGBM regression of the
event's long-trade edge (mean MID - baseline over the held half-hours) from REMIT fields, day-ahead tightness over the
traded window and capacity already out. Monotone +1 in lost_mw. Threshold / horizon / sizing tuned on 2023 (fit 2021-22)."""
import sys, json, pickle, os
import numpy as np, pandas as pd, lightgbm as lgb
sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from evaluate import score, event_targets
import features_b as fb
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "model_b.pkl")
HORIZONS = [2, 4, 6]
# entry rule: ("gbp", v): predicted edge in GBP/MWh > v ; ("rel", k): predicted edge / price level > k AND predicted GBP edge > 5 (costs+slippage)
THRESH = [("gbp", v) for v in [0, 2, 4, 6, 8, 10, 12, 15, 20, 25]] + [("rel", k) for k in [0.02, 0.04, 0.06, 0.08, 0.1, 0.12, 0.15, 0.2]]
SIZINGS = ["flat50", "flat25", "prop"]
# target modes: "abs" = edge in GBP/MWh; "rel" = edge / price level (window p_avg30), predicted back to GBP by * level.
MODES = {"abs": dict(objective="huber", alpha=15.0), "rel": dict(objective="huber", alpha=0.15)}
def level(X): return X.w_p_avg30.clip(lower=20).values

def clean(ev):
    return ev[ev.publishTime.notna() & (ev.publish_lag_min.abs() <= 1440) & (ev.lost_mw > 0)].copy()

def make_model(obj):
    mono = [1 if c == "lost_mw" else 0 for c in fb.FEATS]
    return lgb.LGBMRegressor(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=150, subsample=0.8, subsample_freq=1,
                             colsample_bytree=0.8, reg_lambda=5.0, monotone_constraints=mono, monotone_constraints_method="intermediate", n_jobs=1,
                             verbose=-1, random_state=0, **MODES[obj])

def fit(X, y, obj):
    y = y / level(X) if obj == "rel" else y
    lo, hi = np.nanpercentile(y, [2, 98])
    m = make_model(obj); m.fit(X, y.clip(lo, hi), categorical_feature=["fuel"]); return m

def predict_gbp(m, X, obj):
    p = m.predict(X)
    return p * level(X) if obj == "rel" else p

def size_of(pred, lev, thr, sizing):
    kind, v = thr
    if kind == "gbp": sc, go, scale = pred, pred > v, 20.0
    else: sc = pred / lev; go, scale = (sc > v) & (pred > 5.0), 0.2
    if sizing == "flat50": s = np.full(len(pred), 50.0)
    elif sizing == "flat25": s = np.full(len(pred), 25.0)
    else: s = np.clip(50 * (sc - v + scale / 4) / scale, 10, 50)
    return np.where(go, s, 0.0)

def to_trades(mrid, pred, lev, thr, sizing, H):
    t = pd.DataFrame({"mrid": np.asarray(mrid), "size_mw": size_of(np.asarray(pred), np.asarray(lev), thr, sizing), "horizon_h": float(H)})
    return t[t.size_mw > 0].reset_index(drop=True)

_FAST = {}
def fast_score(trades, cost=2.0, slippage=0.0, max_open=50.0, daily_loss=10_000.0):
    """numpy re-implementation of harness score() logic (same entry/held/limits) used ONLY for tuning speed."""
    if not _FAST:
        hh = pd.read_parquet(fb.D + "hh_features.parquet", columns=["t", "mid", "baseline"]).dropna().set_index("t").sort_index()
        ev = pd.read_parquet(fb.D + "events.parquet").set_index("mrid")
        _FAST.update(hix=hh.index.values.astype("datetime64[ns]"), edge=(hh.mid - hh.baseline).values, ev=ev)
    hix, edge, ev = _FAST["hix"], _FAST["edge"], _FAST["ev"]
    t = trades.join(ev[["publishTime", "eventEndTime"]], on="mrid", how="inner").sort_values("publishTime")
    entry = (t.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = pd.concat([entry + pd.to_timedelta(t.horizon_h.clip(0.5, 12), unit="h"), t.eventEndTime.fillna(entry + pd.Timedelta("12h"))], axis=1).min(axis=1)
    i0 = np.searchsorted(hix, entry.values.astype("datetime64[ns]")); i1 = np.searchsorted(hix, end.values.astype("datetime64[ns]"))
    days = entry.dt.tz_convert("Europe/London").dt.date.values
    open_mw = np.zeros(len(hix)); day_pnl = {}; rows = []
    for k, sz in enumerate(t.size_mw.values):
        a, b = i0[k], i1[k]
        if b <= a: continue
        d = days[k]
        if day_pnl.get(d, 0) <= -daily_loss: continue
        size = min(abs(sz), max(max_open - open_mw[a:b].max(), 0))
        if size == 0: continue
        open_mw[a:b] += size
        pm = float(edge[a:b].mean()) - cost - slippage; mwh = size * 0.5 * (b - a); pnl = pm * mwh
        day_pnl[d] = day_pnl.get(d, 0) + pnl; rows.append((pd.Timestamp(d), mwh, pnl))
    return pd.DataFrame(rows, columns=["day", "mwh", "pnl"])

def year_stats(trades, slippage, year=2023):
    tr = fast_score(trades, slippage=slippage)
    if tr.empty: return {"pnl": 0.0, "sharpe": 0.0, "trades": 0, "gbp_mwh": 0.0, "mwh": 0.0}
    tr = tr[tr.day.dt.year == year]
    d = tr.groupby("day").pnl.sum()
    alld = pd.Series(0.0, index=pd.date_range(f"{year}-01-01", f"{year}-12-31")); alld.loc[d.index] = d.values
    return {"pnl": float(tr.pnl.sum()), "sharpe": float(alld.mean() / alld.std() * np.sqrt(365)) if alld.std() > 0 else 0.0,
            "trades": len(tr), "gbp_mwh": float(tr.pnl.sum() / tr.mwh.sum()), "mwh": float(tr.mwh.sum())}

def make_trades(events_df, model_path=MODEL_PATH):
    """events_df: rows in events.parquet format. Returns DataFrame mrid,size_mw,horizon_h. Uses only info known at publish."""
    with open(model_path, "rb") as f: art = pickle.load(f)
    ev = clean(events_df)
    all_ev = pd.read_parquet(fb.D + "events.parquet")
    all_ev = pd.concat([all_ev, events_df[~events_df.mrid.isin(all_ev.mrid)]]) if len(events_df) else all_ev
    X = fb.build(ev, art["H"], all_ev=clean(all_ev))
    ok = X.n_hh.notna().values
    pred = predict_gbp(art["model"], X[ok], art["obj"])
    return to_trades(ev.mrid.values[ok], pred, level(X[ok]), tuple(art["thr"]), art["sizing"], art["H"])

def main():
    allev = clean(pd.read_parquet(fb.D + "events.parquet"))
    ev = allev[(allev.publishTime >= "2021-01-01") & (allev.publishTime < "2025-01-01")].set_index("mrid", drop=False)
    is_tr = (ev.publishTime < "2024-01-01").values
    fit_in = (ev.publishTime < "2023-01-01").values; tune = is_tr & ~fit_in
    feats, targ, log = {}, {}, {"tuning": []}
    for H in HORIZONS:
        X = fb.build(ev, H, all_ev=allev); feats[H] = X
        targ[H] = event_targets(horizon_h=H).target_gbp_mwh.reindex(ev.index)
    # stage A: pick objective by 2023 rank-IC (avg over horizons)
    best = None
    for obj in MODES:
        for H in HORIZONS:
            X, y = feats[H], targ[H]
            a = fit_in & y.notna().values & X.n_hh.notna().values; b = tune & X.n_hh.notna().values
            m = fit(X[a], y[a], obj); p = predict_gbp(m, X[b], obj)
            ic = float(pd.Series(p).corr(pd.Series(y[b].values), method="spearman"))
            # stage B: threshold x sizing grid on 2023 (slippage 3 for selection)
            for thr in THRESH:
                for sz in SIZINGS:
                    tr = to_trades(ev.mrid.values[b], p, level(X[b]), thr, sz, H)
                    if len(tr) < 30: continue
                    s3 = year_stats(tr, 3.0)
                    row = dict(obj=obj, H=H, thr_kind=thr[0], thr=thr[1], sizing=sz, ic=round(ic, 4), n=s3["trades"], pnl0=round(s3["pnl"] + 3 * s3["mwh"]), pnl3=round(s3["pnl"]),
                               sh3=round(s3["sharpe"], 2), gbp_mwh3=round(s3["gbp_mwh"], 2))
                    log["tuning"].append(row)
    tun = pd.DataFrame(log["tuning"]).sort_values("sh3", ascending=False)
    tun.to_csv(os.path.join(HERE, "tuning_2023.csv"), index=False)
    # choose: best 2023 sharpe at slippage 3 among configs with positive P&L and >= 50 trades
    cand = tun[(tun.n >= 50) & (tun.pnl3 > 0)]
    pick = (cand if len(cand) else tun).iloc[0]
    H, thr, sz, obj = int(pick.H), (pick.thr_kind, float(pick.thr)), pick.sizing, pick.obj
    print("PICK", dict(pick))
    # refit on all of 2021-2023
    X, y = feats[H], targ[H]
    a = is_tr & y.notna().values & X.n_hh.notna().values
    model = fit(X[a], y[a], obj)
    with open(MODEL_PATH, "wb") as f: pickle.dump({"model": model, "H": H, "thr": thr, "sizing": sz, "obj": obj, "feats": fb.FEATS}, f)
    ok = X.n_hh.notna().values
    pred = pd.Series(np.nan, index=ev.index); pred[ok] = predict_gbp(model, X[ok], obj)
    trn = to_trades(ev.mrid.values[is_tr & ok], pred[is_tr & ok].values, level(X[is_tr & ok]), thr, sz, H)
    val = to_trades(ev.mrid.values[~is_tr & ok], pred[~is_tr & ok].values, level(X[~is_tr & ok]), thr, sz, H)
    trn.to_parquet(os.path.join(HERE, "trades_train.parquet"), index=False); val.to_parquet(os.path.join(HERE, "trades_val.parquet"), index=False)
    out = {"pick": {k: (v.item() if hasattr(v, "item") else v) for k, v in dict(pick).items()},
           "train_insample_s0": score(trn, "train"), "train_insample_s3": score(trn, "train", slippage=3.0),
           "val_s0": score(val, "val"), "val_s3": score(val, "val", slippage=3.0)}
    # SHAP on 2021-23 training rows
    import shap
    sv = shap.TreeExplainer(model).shap_values(X[a])
    if obj == "rel": sv = sv * level(X[a])[:, None]  # express contributions in GBP/MWh
    imp = pd.Series(np.abs(sv).mean(0), index=fb.FEATS).sort_values(ascending=False)
    direc = {c: float(np.corrcoef(X[a][c].fillna(X[a][c].median()), sv[:, i])[0, 1]) for i, c in enumerate(fb.FEATS)}
    out["shap_top"] = [(c, round(float(imp[c]), 2), round(direc[c], 2)) for c in imp.index[:10]]
    print(json.dumps(out, indent=1, default=str))
    with open(os.path.join(HERE, "results.json"), "w") as f: json.dump(out, f, indent=1, default=str)

if __name__ == "__main__":
    main()
