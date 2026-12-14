"""Variant A - "Rule of thumb": ridge regression of the event edge on lost MW, a day-ahead tightness measure,
their interaction and a peak-hours share. Long only, 10-50 MW sized by predicted edge above a threshold tuned on 2023."""
import sys, json, itertools
sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness"); sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/variants/A")
import numpy as np, pandas as pd
from sklearn.linear_model import Ridge
from evaluate import score, event_targets
import feats

OUT = __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/variants/A/"
HORIZON = 6.0
TERMS = ["lost_gw", "tight", "lost_x_tight", "peak"]
P = {}  # fitted state: tight definition, scaling, ridge model, threshold, slope

def universe(X):
    """Interpretable eligibility filter (known at publish time)."""
    return (X.eventType.isin(["Production unavailability", "Transmission unavailability"]) & (X.lost_gw > 0)
            & (X.publish_lag_min.abs() <= 1440) & (X.n_hh > 0) & X[["nd_rel", "mg_rel", "peak", "p_avg30"]].notna().all(axis=1))

def design(X, tdef, mu=None, sd=None):
    if tdef == "nd": raw = X.nd_rel
    elif tdef == "mg": raw = -X.mg_rel
    else: raw = X.nd_rel - X.mg_rel
    if mu is None: mu, sd = float(raw.mean()), float(raw.std())
    Z = pd.DataFrame(index=X.index)
    Z["lost_gw"] = X.lost_gw
    Z["tight"] = ((raw - mu) / sd).clip(-3, 3)
    Z["lost_x_tight"] = Z.lost_gw * Z.tight
    Z["peak"] = X.peak
    return Z, mu, sd

def fit(X, y, tdef, rel):
    Z, mu, sd = design(X, tdef)
    yy = (y / X.p_avg30) if rel else y
    lo, hi = yy.quantile([0.01, 0.99]); yy = yy.clip(lo, hi)  # winsorise heavy tails
    m = Ridge(alpha=1.0).fit(Z[TERMS], yy)
    return {"tdef": tdef, "rel": rel, "mu": mu, "sd": sd, "m": m}

def predict(st, X):
    Z, _, _ = design(X, st["tdef"], st["mu"], st["sd"])
    p = st["m"].predict(Z[TERMS])
    return pd.Series(p * X.p_avg30.values if st["rel"] else p, index=X.index)

def to_trades(pred, thr, slope, H=6.0):
    t = pred[pred > thr]
    size = np.clip(10 + slope * (t - thr), 10, 50).round(1)
    return pd.DataFrame({"mrid": t.index, "size_mw": size.values, "horizon_h": H})

def make_trades(events_df, state=None):
    """events_df: rows like events.parquet. Returns trades (mrid, size_mw, horizon_h). Uses the fitted global P unless state given."""
    if state is None and not P:
        import pickle; P.update(pickle.load(open(OUT + "state.pkl", "rb")))
    st = state or P
    X = feats.build(events_df, st["H"])
    X = X[universe(X)]
    if st["prompt"]: X = X[X.publish_lag_min.between(-60, 30)]
    return to_trades(predict(st, X), st["thr"], st["slope"], st["H"])

def load(a, b):
    e = pd.read_parquet(feats.D + "events.parquet")
    return e[(e.publishTime >= a) & (e.publishTime < b)]

if __name__ == "__main__":
    ev_tr = load("2021-01-01", "2024-01-01")
    data = {}
    for H in [3.0, 6.0, 12.0]:
        X = feats.build(ev_tr, H); X = X[universe(X)].join(event_targets(H).target_gbp_mwh).dropna(subset=["target_gbp_mwh"])
        data[H] = X
    # inner validation: fit 2021-22, choose horizon, prompt-only filter, tightness definition, scaling, threshold, slope on 2023
    grid = []
    for H, prompt, tdef, rel in itertools.product(data, [False, True], ["nd", "mg", "both"], [True, False]):
        X = data[H]
        if prompt: X = X[X.publish_lag_min.between(-60, 30)]
        fitm = X.publishTime < "2023-01-01"; tun = ~fitm
        st = fit(X[fitm], X.target_gbp_mwh[fitm], tdef, rel)
        pr = predict(st, X[tun]); y23, nh = X.target_gbp_mwh[tun], X.n_hh[tun]
        for thr, slope in itertools.product([0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15], [2, 5, 10]):
            sel = pr > thr
            if sel.sum() < 30: continue
            mwh = np.clip(10 + slope * (pr[sel] - thr), 10, 50) * 0.5 * nh[sel]
            # fast proxy of scorer P&L (no position/loss limits) at slippage 0 and 3
            grid.append({"H": H, "prompt": prompt, "tdef": tdef, "rel": rel, "thr": thr, "slope": slope, "n": int(sel.sum()),
                         "frac": float(sel.mean()), "proxy_s0": float(((y23[sel] - 2) * mwh).sum()), "proxy_s3": float(((y23[sel] - 5) * mwh).sum())})
    g = pd.DataFrame(grid).sort_values("proxy_s3", ascending=False)
    g.to_csv("/tmp/gridA.csv", index=False)
    if "--gridonly" in sys.argv: sys.exit()
    # confirm the top proxy configs with the real scorer on 2023 events only
    top = g.head(8).copy(); r0, r3 = [], []
    for r in top.itertuples():
        X = data[r.H]; X = X[X.publish_lag_min.between(-60, 30)] if r.prompt else X
        fitm = X.publishTime < "2023-01-01"
        tr = to_trades(predict(fit(X[fitm], X.target_gbp_mwh[fitm], r.tdef, r.rel), X[~fitm]), r.thr, r.slope)
        r0.append(score(tr, "train")["pnl_gbp"]); r3.append(score(tr, "train", slippage=3.0)["pnl_gbp"])
    top["pnl23_s0"] = r0; top["pnl23_s3"] = r3; g = top.sort_values("pnl23_s3", ascending=False)
    g.to_csv(OUT + "tuning_2023.csv", index=False)
    print("top 2023 configs:\n", g.to_string(index=False))
    best = g.iloc[0]

    # refit on all 2021-23 with chosen config; keep the 2023-chosen trade rate by mapping thr to the same quantile of refit predictions on 2023
    HORIZON = float(best.H); PROMPT = bool(best.prompt)
    X = data[HORIZON]; X = X[X.publish_lag_min.between(-60, 30)] if PROMPT else X
    st = fit(X, X.target_gbp_mwh, best.tdef, bool(best.rel))
    p23 = predict(st, X[X.publishTime >= "2023-01-01"])
    st.update(thr=float(p23.quantile(1 - best.frac)), slope=float(best.slope), H=HORIZON, prompt=PROMPT)
    P.update(st)
    import pickle; pickle.dump(st, open(OUT + "state.pkl", "wb"))
    coefs = dict(zip(TERMS, np.round(st["m"].coef_, 4))); coefs["intercept"] = round(float(st["m"].intercept_), 4)
    print("chosen:", best.to_dict(), "final thr:", round(st["thr"], 3), "coefs:", coefs, "tight mu/sd:", round(st["mu"], 3), round(st["sd"], 3))
    tr_train = make_trades(ev_tr); tr_train.to_parquet(OUT + "trades_train.parquet", index=False)
    if "--noval" in sys.argv:
        for sl in (0.0, 3.0): print("train", sl, json.dumps(score(tr_train, "train", slippage=sl)))
        sys.exit()
    ev_val = load("2024-01-01", "2025-01-01")
    tr_val = make_trades(ev_val); tr_val.to_parquet(OUT + "trades_val.parquet", index=False)
    res = {"train_s0": score(tr_train, "train"), "train_s3": score(tr_train, "train", slippage=3.0),
           "val_s0": score(tr_val, "val"), "val_s3": score(tr_val, "val", slippage=3.0)}
    for k, v in res.items(): print(k, json.dumps(v))
    json.dump({"config": {k: (v.item() if hasattr(v, "item") else v) for k, v in best.items()}, "final_thr": st["thr"], "coefs": {k: float(v) for k, v in coefs.items()}, "results": res}, open(OUT + "results.json", "w"), indent=1, default=str)
