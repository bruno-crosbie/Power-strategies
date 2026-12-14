"""Variant H: System-price exit.
Hypothesis: intraday MID already prices outages, but the imbalance (system) price, which carries the SO's
balancing cost when the system is short, captures more of the shock in tight periods.
Buy SIZE MW for HORIZON h after a big unplanned supply outage when day-ahead margin/net demand say the system is
tight, valued at SSP. Rule grid (+ one small ridge candidate) fit on 2021-22, chosen on 2023 (inner validation),
val 2024 scored once at the end with price='ssp' (primary) and price='mid' (comparison)."""
import sys, os, json, itertools, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, __import__("os").environ.get("REMIT_HOME", "/home/user/remit") + "/harness")
from feats import event_features, D
from evaluate import score, event_targets

SIZE = 25.0
PRICE = "ssp"
PARAMS_FILE = os.path.join(HERE, "chosen_params.json")
TIGHT = {"none": lambda f: np.ones(len(f), bool),
         "m<2000": lambda f: f.margin_min < 2000,
         "m<4000": lambda f: f.margin_min < 4000,
         "m<6000": lambda f: f.margin_min < 6000,
         "lost/m>0.15": lambda f: f.lost_over_margin > 0.15,
         "nd>22000": lambda f: f.nd_max > 22000}
WINDOW = {"any": lambda f: np.ones(len(f), bool),
          "peak": lambda f: f.has_peak,
          "nopeak": lambda f: ~f.has_peak}
RIDGE_X = ["log_lost", "margin_k", "nd_k", "frac_peak", "lom"]

def ridge_X(f):
    return np.column_stack([np.log1p(f.lost_mw), np.clip(f.margin_min.fillna(8000), -3000, 15000) / 1000,
                            f.nd_mean.fillna(18000) / 1000, f.frac_peak, np.clip(f.lost_over_margin.fillna(0), 0, 2)])

def signal(f, p):
    m = (f.n_hh > 0) & f.lag_ok & f.supply & (f.lost_mw >= p["lost_mw"])
    if p["kind"] == "rule":
        m &= np.asarray(TIGHT[p["tight"]](f), bool) & np.asarray(WINDOW[p["window"]](f), bool)
    else:
        pred = ridge_X(f) @ np.array(p["coef"]) + p["intercept"]
        m &= pred >= p["thr"]
    return np.asarray(m, bool)

def make_trades(events_df, params=None):
    """events_df: rows of events.parquet (REMIT fields at publish time). Returns mrid/size_mw/horizon_h.
    Score with price='ssp' (the variant's exit price)."""
    if params is None:
        params = json.load(open(PARAMS_FILE))
    f = event_features(events_df, params["horizon_h"])
    f = f[signal(f, params)]
    return pd.DataFrame({"mrid": f.mrid.values, "size_mw": SIZE, "horizon_h": float(params["horizon_h"])})

_FH = {}
def fast_score(trades, slippage=0.0, price="ssp", cost=2.0, max_open=50.0, daily_loss=10_000.0):
    """Numpy replica of harness score() (same entry/hold/limit rules) used ONLY to speed up the tuning grid.
    Final reported numbers come from the official harness score()."""
    if price not in _FH:
        x = pd.read_parquet(D + "hh_features.parquet", columns=["t", price, "baseline"]).dropna().set_index("t").sort_index()
        _FH[price] = (x.index, (x[price] - x.baseline).values)
    if "_ev" not in _FH:
        _FH["_ev"] = pd.read_parquet(D + "events.parquet", columns=["mrid", "publishTime", "eventEndTime"]).set_index("mrid")
    idx, edge = _FH[price]; ev = _FH["_ev"]
    t = trades.join(ev, on="mrid", how="inner")
    t = t[t.size_mw != 0].sort_values("publishTime", kind="stable")
    if t.empty: return {"trades": 0, "pnl_gbp": 0, "gbp_per_mwh": None}
    entry = (t.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = np.minimum(entry + pd.to_timedelta(np.clip(t.horizon_h.values, 0.5, 12), unit="h"),
                     t.eventEndTime.fillna(entry + pd.Timedelta("12h")))
    i0 = idx.searchsorted(entry); i1 = idx.searchsorted(end)
    days = entry.dt.tz_convert("Europe/London").dt.date.values
    open_mw = np.zeros(len(idx)); day_pnl = {}; pnl = []; mwh = []
    for k, (a, b, sz) in enumerate(zip(i0, i1, t.size_mw.values)):
        if b <= a: continue
        d = days[k]
        if day_pnl.get(d, 0) <= -daily_loss: continue
        room = max_open - open_mw[a:b].max()
        size = float(np.sign(sz) * min(abs(sz), max(room, 0)))
        if size == 0: continue
        open_mw[a:b] += abs(size)
        pm = float(np.mean(np.sign(size) * edge[a:b])) - cost - slippage
        m = abs(size) * 0.5 * (b - a); p = pm * m
        day_pnl[d] = day_pnl.get(d, 0) + p; pnl.append(p); mwh.append(m)
    if not pnl: return {"trades": 0, "pnl_gbp": 0, "gbp_per_mwh": None}
    return {"trades": len(pnl), "pnl_gbp": round(sum(pnl)), "gbp_per_mwh": round(sum(pnl) / sum(mwh), 2)}

def complexity(p):
    if p["kind"] == "ridge": return 4
    return (p["lost_mw"] > 100) + (p["tight"] != "none") + (p["window"] != "any")

if __name__ == "__main__":
    from sklearn.linear_model import Ridge
    ev = pd.read_parquet(D + "events.parquet")
    tr = ev[(ev.publishTime >= "2021-01-01") & (ev.publishTime < "2024-01-01")]
    fit, tune = tr[tr.publishTime < "2023-01-01"], tr[tr.publishTime >= "2023-01-01"]
    rows = []
    def run(p):
        r = {}
        for nm, d in [("2122", fit), ("23", tune)]:
            t = make_trades(d, p)
            for s in (0.0, 3.0):
                x = fast_score(t, slippage=s, price=PRICE)
                r[f"pnl_{nm}_s{int(s)}"] = x["pnl_gbp"]; r[f"gpm_{nm}_s{int(s)}"] = x.get("gbp_per_mwh")
            r[f"n_{nm}"] = x["trades"]
        r23m = fast_score(make_trades(tune, p), price="mid")
        rows.append({**{k: v for k, v in p.items() if k not in ("coef",)}, "cx": complexity(p), **r, "pnl_23_mid_s0": r23m["pnl_gbp"]})
    for H, l, t, w in itertools.product([2, 4, 6], [100, 200, 300, 500], TIGHT, WINDOW):
        run({"kind": "rule", "horizon_h": H, "lost_mw": l, "tight": t, "window": w})
    # small regularised model: ridge on winsorised SSP target, fit on 2021-22 supply outages >= 100 MW
    ridge = {}
    for H in [2, 4, 6]:
        ff = event_features(fit, H).join(event_targets(H, price=PRICE)[["target_gbp_mwh"]], on="mrid")
        ff = ff[(ff.n_hh > 0) & ff.lag_ok & ff.supply & (ff.lost_mw >= 100) & ff.target_gbp_mwh.notna()]
        y = ff.target_gbp_mwh.clip(-150, 150)
        mdl = Ridge(alpha=100.0).fit(ridge_X(ff), y)
        pr = mdl.predict(ridge_X(ff)); ridge[H] = (mdl, pr)
        print(f"ridge H={H} coef", dict(zip(RIDGE_X, mdl.coef_.round(2))), "int", round(mdl.intercept_, 2))
        for q in [0.7, 0.8, 0.9, 0.95]:
            run({"kind": "ridge", "horizon_h": H, "lost_mw": 100, "coef": mdl.coef_.tolist(), "intercept": float(mdl.intercept_),
                 "thr": float(np.quantile(pr, q)), "q": q})
    g = pd.DataFrame(rows); g.to_csv(os.path.join(HERE, "grid.csv"), index=False)
    print(f"{len(g)} combos; top by 2023 SSP pnl (slippage 3):\n", g.sort_values("pnl_23_s3", ascending=False).head(15).to_string())

    # choice: positive after slippage 3 in 2021-22, >= 20 trades in 2023, then best 2023 s3 pnl; simplest within 10%
    ok = g[(g.pnl_2122_s3 > 0) & (g.n_23 >= 20)]
    best = ok.pnl_23_s3.max()
    near = ok[ok.pnl_23_s3 >= best - 0.10 * abs(best)].sort_values(["cx", "pnl_23_s3"], ascending=[True, False])
    c = near.iloc[0]
    if c.kind == "rule":
        params = {"kind": "rule", "horizon_h": int(c.horizon_h), "lost_mw": int(c.lost_mw), "tight": c.tight, "window": c.window}
    else:
        mdl = ridge[int(c.horizon_h)][0]
        params = {"kind": "ridge", "horizon_h": int(c.horizon_h), "lost_mw": 100, "coef": mdl.coef_.tolist(),
                  "intercept": float(mdl.intercept_), "thr": float(c.thr)}
    json.dump(params, open(PARAMS_FILE, "w"), indent=1)
    print("chosen:", params, "\n", c.to_dict())

    if "--tune-only" in sys.argv: sys.exit(0)
    t_tr = make_trades(tr); t_va = make_trades(ev[(ev.publishTime >= "2024-01-01") & (ev.publishTime < "2025-01-01")])
    t_tr.to_parquet(os.path.join(HERE, "trades_train.parquet")); t_va.to_parquet(os.path.join(HERE, "trades_val.parquet"))
    out = {}
    for per, t in [("train", t_tr), ("val", t_va)]:
        for pr in ("ssp", "mid"):
            for s in (0.0, 3.0):
                out[f"{per}_{pr}_s{int(s)}"] = score(t, per, slippage=s, price=pr)
    for k, v in out.items(): print(k, v)
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
