"""Variant D - "Classifier".
Predict P(event target > bar) with a calibrated classifier (logistic regression or LightGBM, chosen on 2023 inner validation),
from REMIT event fields at publish time + day-ahead tightness of the traded half-hours + system MW already out.
Trade long only when P > threshold; size 10..50 MW rising with confidence.

Run:  python model.py   -> tunes on 2021-22 / 2023, refits on 2021-23, scores train and val (2024, slippage 0 and 3) once,
                           writes trades_train.parquet, trades_val.parquet, final_model.pkl, tuning.csv
Use later:  from model import make_trades; make_trades(events_df)   (events_df: rows of events.parquet, any period)
"""
import sys, os, json, pickle, warnings, itertools
sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, lightgbm as lgb
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import roc_auc_score, brier_score_loss
import feats

HERE = os.path.dirname(os.path.abspath(__file__))
SIZE_MIN, SIZE_MAX, SIZE_SPAN = 10.0, 50.0, 0.20   # size ramps from 10 MW at threshold to 50 MW at threshold + 0.20


def eligible(ev):
    """Events we are willing to act on: real lost capacity, sane timestamps, still running at entry."""
    entry = (ev.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    return (ev.publish_lag_min.abs() <= 1440) & (ev.lost_mw > 0) & ev.publishTime.notna() & (ev.eventEndTime.isna() | (ev.eventEndTime > entry))


def make_model(kind):
    if kind == "lr":
        base = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=3000))
    else:
        base = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=100, subsample=0.8,
                                  subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0, verbose=-1)
    # sigmoid calibration on internal 3-fold CV of the training data
    return CalibratedClassifierCV(base, method="sigmoid", cv=3)


def to_trades(idx, p, thr, horizon):
    size = np.where(p > thr, SIZE_MIN + (SIZE_MAX - SIZE_MIN) * np.clip((p - thr) / SIZE_SPAN, 0, 1), 0.0)
    t = pd.DataFrame({"mrid": idx, "size_mw": size, "horizon_h": float(horizon), "prob": p})
    return t[t.size_mw > 0].reset_index(drop=True)


_FS = {}
def fast_score(trades, a, b, cost=2.0, slippage=0.0, max_open=50.0, daily_loss=10_000.0):
    """Numpy replica of harness score() for fast inner tuning (verified against the harness). Returns pnl, mwh, n, sharpe."""
    if not _FS:
        hh = pd.read_parquet(feats.D + "hh_features.parquet", columns=["t", "mid", "baseline"]).dropna().set_index("t").sort_index()
        e = pd.read_parquet(feats.D + "events.parquet").set_index("mrid")
        _FS.update(idx=hh.index, edge=(hh.mid - hh.baseline).values, ev=e[["publishTime", "eventEndTime"]])
    idx, edge = _FS["idx"], _FS["edge"]
    t = trades.join(_FS["ev"], on="mrid", how="inner")
    t = t[(t.publishTime >= a) & (t.publishTime < b) & (t.size_mw != 0)].sort_values("publishTime", kind="stable")
    if t.empty:
        return dict(pnl=0.0, mwh=0.0, n=0, sharpe=0.0)
    entry = (t.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = np.minimum(entry + pd.to_timedelta(np.clip(t.horizon_h.values, 0.5, 12), unit="h"), t.eventEndTime.fillna(entry + pd.Timedelta("12h")))
    i0 = idx.searchsorted(entry); i1 = idx.searchsorted(end)
    days = entry.dt.tz_convert("Europe/London").dt.date.values
    open_mw = np.zeros(len(idx)); day_pnl = {}; pnl_tot = mwh_tot = 0.0; n = 0
    for k, (a0, a1, sz, d) in enumerate(zip(i0, i1, t.size_mw.values, days)):
        if a1 <= a0 or day_pnl.get(d, 0) <= -daily_loss:
            continue
        room = max_open - open_mw[a0:a1].max()
        size = float(np.sign(sz) * min(abs(sz), max(room, 0)))
        if size == 0:
            continue
        open_mw[a0:a1] += abs(size)
        per = float(np.mean(np.sign(size) * edge[a0:a1])) - cost - slippage
        mwh = abs(size) * 0.5 * (a1 - a0); pnl = per * mwh
        day_pnl[d] = day_pnl.get(d, 0) + pnl; pnl_tot += pnl; mwh_tot += mwh; n += 1
    alld = pd.Series(0.0, index=pd.date_range(a, pd.Timestamp(b) - pd.Timedelta("1D")))
    ds = pd.Series(day_pnl); ds.index = pd.to_datetime(ds.index); alld.loc[ds.index] = ds.values
    sh = float(alld.mean() / alld.std() * np.sqrt(365)) if alld.std() > 0 else 0.0
    return dict(pnl=pnl_tot, mwh=mwh_tot, n=n, sharpe=sh)


def make_trades(events_df, model_path=os.path.join(HERE, "final_model.pkl")):
    """events_df: DataFrame of events (columns as events.parquet, mrid as column or index). Returns trades (mrid, size_mw, horizon_h, prob).
    Pass the full event stream (not a subset) so the 'recent events' concurrency features see all earlier messages."""
    with open(model_path, "rb") as f:
        M = pickle.load(f)
    ev = events_df.set_index("mrid") if "mrid" in events_df.columns else events_df
    ev = ev[eligible(ev)]
    if ev.empty:
        return pd.DataFrame(columns=["mrid", "size_mw", "horizon_h", "prob"])
    X = feats.build(ev, M["horizon"])[M["cols"]]
    p = M["model"].predict_proba(X)[:, 1]
    return to_trades(ev.index.values, p, M["thr"], M["horizon"])


def reliability(y, p, bins=(0, .3, .4, .5, .6, .7, 1)):
    b = pd.cut(p, bins)
    return pd.DataFrame({"n": pd.Series(y).groupby(b, observed=True).size(), "mean_p": pd.Series(p).groupby(b, observed=True).mean().round(3),
                         "hit": pd.Series(y).groupby(b, observed=True).mean().round(3)})


if __name__ == "__main__":
    from evaluate import score, event_targets
    ev_all = pd.read_parquet(feats.D + "events.parquet").set_index("mrid")
    ev = ev_all[(ev_all.publishTime >= "2021-01-01") & (ev_all.publishTime < "2024-01-01")]   # training period only
    ev = ev[eligible(ev)]
    HORIZONS, BARS, KINDS, THRS = (3, 6, 12), (2.0, 5.0), ("lr", "gb"), np.round(np.arange(0.45, 0.801, 0.025), 3)
    Xh = {h: feats.build(ev, h) for h in HORIZONS}
    Yh = {h: event_targets(h).target_gbp_mwh.reindex(ev.index) for h in HORIZONS}
    yr = ev.publishTime.dt.year
    fit_m, tun_m = (yr <= 2022).values, (yr == 2023).values

    # ---- inner tuning: fit 2021-22, choose model/bar/horizon/threshold on 2023 P&L (scorer, slippage 0 and 3) ----
    rows, preds = [], {}
    for h, bar, kind in itertools.product(HORIZONS, BARS, KINDS):
        X, y = Xh[h], Yh[h]
        ok = y.notna().values
        yb = (y > bar).astype(int)
        m = make_model(kind).fit(X[fit_m & ok], yb[fit_m & ok])
        p = m.predict_proba(X[tun_m])[:, 1]
        o2 = ok[tun_m]
        auc, brier = roc_auc_score(yb[tun_m][o2], p[o2]), brier_score_loss(yb[tun_m][o2], p[o2])
        preds[(h, bar, kind)] = (p, yb[tun_m][o2].values, o2)
        for thr in THRS:
            tr = to_trades(ev.index[tun_m], p, thr, h)
            if len(tr) < 30:
                continue
            r0, r3 = (fast_score(tr, "2023-01-01", "2024-01-01", slippage=s) for s in (0.0, 3.0))
            rows.append(dict(h=h, bar=bar, kind=kind, thr=thr, auc=round(auc, 3), brier=round(brier, 4), trades=r0["n"], pnl0=round(r0["pnl"]),
                             pnl3=round(r3["pnl"]), gbp_mwh0=round(r0["pnl"] / r0["mwh"], 2), sharpe0=round(r0["sharpe"], 2), sharpe3=round(r3["sharpe"], 2)))
        print(h, bar, kind, "auc", round(auc, 3), "brier", round(brier, 4), flush=True)
    tun = pd.DataFrame(rows)
    # objective: average of slippage-0 and slippage-3 Sharpe on 2023, smoothed over neighbouring thresholds to avoid a lucky spike
    tun["obj"] = (tun.sharpe0 + tun.sharpe3) / 2
    tun["obj_s"] = np.nan
    for _, g in tun.groupby(["h", "bar", "kind"]):
        tun.loc[g.index, "obj_s"] = g.obj.astype(float).rolling(3, center=True, min_periods=1).mean().values
    tun.to_csv(os.path.join(HERE, "tuning.csv"), index=False)
    best = tun.sort_values("obj_s", ascending=False).iloc[0]
    print("\nTop configs on 2023:\n", tun.sort_values("obj_s", ascending=False).head(10).to_string(index=False))
    H, BAR, KIND, THR = int(best.h), float(best.bar), best.kind, float(best.thr)
    p, yt, _ = preds[(H, BAR, KIND)]
    print("\nCalibration of chosen config on 2023 (fit 2021-22):\n", reliability(yt, p[_]).to_string())

    if os.environ.get("TUNE_ONLY"):
        sys.exit(0)
    # ---- final fit on all of 2021-23 ----
    X, y = Xh[H], Yh[H]; ok = y.notna().values
    model = make_model(KIND).fit(X[ok], (y[ok] > BAR).astype(int))
    M = dict(model=model, cols=list(X.columns), horizon=H, bar=BAR, kind=KIND, thr=THR)
    with open(os.path.join(HERE, "final_model.pkl"), "wb") as f:
        pickle.dump(M, f)
    if KIND == "gb":
        imp = np.mean([c.estimator.booster_.feature_importance("gain") for c in model.calibrated_classifiers_], axis=0)
        print("\nTop drivers (LightGBM gain):\n", pd.Series(imp, X.columns).sort_values(ascending=False).head(12).round(0).to_string())
    else:
        coef = np.mean([c.estimator[-1].coef_[0] for c in model.calibrated_classifiers_], axis=0)
        print("\nTop drivers (standardised LR coef):\n", pd.Series(coef, X.columns).sort_values(key=abs, ascending=False).head(12).round(3).to_string())

    # ---- trades & scores: train (in-sample) and val (2024, scored once) ----
    trades_train = make_trades(ev_all[(ev_all.publishTime >= "2021-01-01") & (ev_all.publishTime < "2024-01-01")].reset_index())
    ev_val = ev_all[(ev_all.publishTime >= "2024-01-01") & (ev_all.publishTime < "2025-01-01")]
    trades_val = make_trades(ev_val.reset_index())
    trades_train.to_parquet(os.path.join(HERE, "trades_train.parquet"), index=False)
    trades_val.to_parquet(os.path.join(HERE, "trades_val.parquet"), index=False)
    out = {"params": dict(horizon_h=H, bar=BAR, kind=KIND, thr=THR, size="10->50 MW over p in [thr, thr+0.2]"),
           "train_s0": score(trades_train, "train"), "train_s3": score(trades_train, "train", slippage=3.0),
           "val_s0": score(trades_val, "val"), "val_s3": score(trades_val, "val", slippage=3.0)}
    print(json.dumps(out, indent=1, default=str))
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1, default=str)
