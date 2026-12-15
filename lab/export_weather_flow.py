"""Export the round-3 weather fade pipeline for the lab's animated "how it runs" view (docs/lab/data/weather_flow.json).

For every delivery hour from the first walk-forward prediction (Oct 2022) to the latest auction result:
  inputs    Elexon wind and demand forecasts (latest vintage <= 09:00 UK on D-1), residual demand, lagged gas SAP,
            D-1 day-ahead level, D-2 realised spread, D-2 wind forecast error, metered wind (after delivery)
  ridge_spread3  per-feature contribution to the predicted spread (GBP/MWh), the prediction and the position
  ridge_limit3   fair day-ahead price (price at which the predicted spread is zero), buy-below / sell-above
                 limits and the position
  outcome   N2EX day-ahead clearing price, intraday MID, P&L per model (10 MW, GBP 3/MWh round trip)
Per monthly refit: ridge_spread3 weights (GBP/MWh per 1 std. dev., averaged over hour bands), training size,
ridge_limit3 beta. The same code as live.py is used, so live days match the paper-trade ledger.

Run from the repo root after `python -c "import live; live.download()"` in weather-fade/day-ahead:
    python lab/export_weather_flow.py            full history -> weather_flow.json (~4 MB, refreshed by hand)
    python lab/export_weather_flow.py --recent   last 45 days -> weather_flow_live.json (small; written by the
                                                 weather-fade workflow after each paper-trade run, so the repo
                                                 does not take a 4 MB commit twice a day). The page replaces the
                                                 overlapping days of the full file with it.
"""
from __future__ import annotations

import json
import os
import sys
import warnings

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

warnings.filterwarnings("ignore")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WF = os.path.join(ROOT, "weather-fade", "day-ahead")
sys.path.insert(0, WF)
os.chdir(WF)

import config as C  # noqa: E402
import features3  # noqa: E402
from variants3 import ridge_spread3 as S  # noqa: E402
from variants3 import ridge_limit3 as LIM  # noqa: E402

RECENT = "--recent" in sys.argv
OUT = os.path.join(ROOT, "docs", "lab", "data", "weather_flow_live.json" if RECENT else "weather_flow.json")
FEATS = {
    "res_rel": "Residual demand vs 28-day level, hour",
    "res_day_rel": "Residual demand vs 28-day level, day",
    "res_vs_prev": "Residual demand vs yesterday",
    "wind_share": "Wind share of demand",
    "dem": "Demand level",
    "ihr_prev": "Implied heat rate, D-1",
    "dprev_rel": "D-1 same-hour price shape",
    "sp_d2": "D-2 spread, same hour",
    "sp_d2m": "D-2 spread, daily mean",
    "werr": "D-2 wind forecast error",
    "weekend": "Weekend",
}


def main():
    df = features3.build()
    df = df.sort_values("hour").reset_index(drop=True)
    Z, lvl = S.design(df), S.level(df)
    p = S.PARAMS
    y = (df.spread / lvl).clip(-p["clip"], p["clip"])
    n = len(df)
    contrib = {c: np.full(n, np.nan) for c in S.COLS}
    hour_eff = np.full(n, np.nan)
    pred = np.full(n, np.nan)
    refits = []
    for tr, te in S.months(df):
        mu, sd = Z[tr].mean(), Z[tr].std().replace(0, 1)
        m = Ridge(alpha=p["alpha"]).fit((Z[tr] - mu) / sd, y[tr])
        coef = pd.Series(m.coef_, index=Z.columns)
        Zt = (Z[te] - mu) / sd
        ti = np.where(te)[0]
        L = lvl[te].to_numpy()
        for c in S.COLS:
            cols = [c] + [f"{c}_b{i}" for i in range(len(S.BANDS))]
            contrib[c][ti] = (Zt[cols] @ coef[cols]).to_numpy() * L
        hcols = [f"h{h}" for h in range(24)]
        hour_eff[ti] = ((Zt[hcols] @ coef[hcols]).to_numpy() + m.intercept_) * L
        pred[ti] = m.predict(Zt) * L
        lv = float(lvl[tr].median())
        w = {c: round(float(coef[c] + np.mean([coef[f"{c}_b{i}"] for i in range(len(S.BANDS))])) * lv, 2) for c in S.COLS}
        month = df.delivery_day[te].iloc[0].strftime("%Y-%m")
        refits.append({"month": month, "n_train_days": int(df.delivery_day[tr].nunique()),
                       "train_to": df.delivery_day[tr].max().strftime("%Y-%m-%d"), "w": w})

    pos_s = np.where(pred > p["th"], 1, np.where(pred < -p["th"], -1, 0))
    pos_s = np.where(np.isnan(pred), 0, pos_s)

    # limit model: base, beta per hour -> fair price and limits
    pl = LIM.PARAMS
    yl = (df.spread / lvl).clip(-pl["clip"], pl["clip"])
    dr = (df.da / lvl - 1).clip(-2, 2)
    base, beta = np.full(n, np.nan), np.full(n, np.nan)
    betas = {}
    for tr, te in S.months(df):
        mu, sd = Z[tr].mean(), Z[tr].std().replace(0, 1)
        Zs = (Z - mu) / sd
        dsd = dr[tr].std()
        D = Zs[tr].assign(dr=dr[tr] / dsd)
        m = Ridge(alpha=pl["alpha"]).fit(D, yl[tr])
        c = pd.Series(m.coef_, index=D.columns)
        base[te.to_numpy()] = (m.intercept_ + Zs[te] @ c[Zs.columns]).to_numpy()
        beta[te.to_numpy()] = c["dr"] / dsd
        betas[df.delivery_day[te].iloc[0].strftime("%Y-%m")] = round(float(c["dr"] / dsd), 3)
    for r in refits:
        r["beta"] = betas.get(r["month"])
    L = lvl.to_numpy()
    ok = beta < -1e-3
    fair = np.where(ok, L * (1 - base / beta), np.nan)
    buy_below = np.where(ok, L * (1 + (pl["th"] / L - base) / beta), np.nan)
    sell_above = np.where(ok, L * (1 + (-pl["th"] / L - base) / beta), np.nan)
    da = df.da.to_numpy()
    pos_l = np.where(da < buy_below, 1, np.where(da > sell_above, -1, 0))

    keep = ~np.isnan(pred)
    if RECENT:
        keep &= (df.delivery_day >= df.delivery_day.max() - pd.Timedelta(days=45)).to_numpy()
    mid = df.mid.to_numpy()

    def pnl(pos):
        v = np.where(pos != 0, pos * (mid - da) * C.POSITION_MW - C.COST_GBP_MWH * C.POSITION_MW, 0.0)
        return np.where(np.isnan(mid), np.nan, v)

    def col(a, d=1):
        a = np.asarray(a, dtype=float)[keep]
        if d == 0:
            return [None if not np.isfinite(v) else int(round(v)) for v in a]
        return [None if not np.isfinite(v) else round(float(v), d) for v in a]

    sub = df[keep]
    out = {
        "generated_utc": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M"),
        "split": {"train_end": C.TRAIN_END, "valid_end": C.VALID_END, "live_start": "2026-12-15"},
        "params": {"spread": S.PARAMS, "limit": LIM.PARAMS, "mw": C.POSITION_MW, "cost": C.COST_GBP_MWH},
        "feats": [{"id": c, "label": FEATS[c]} for c in S.COLS],
        "refits": refits,
        "day": [d.strftime("%Y-%m-%d") for d in sub.delivery_day],
        "hour_uk": sub.hour_uk.astype(int).tolist(),
        "wind_fc": col(df.elexon_wind_fc, 0), "demand_fc": col(df.elexon_demand_fc, 0),
        "wind_mw": col(df.wind_mw, 0), "gas": col(df.gas_sap, 1), "level": col(L, 1),
        "sp_d2m": col(df.spread_d2_mean, 1),
        "da": col(da, 2), "mid": col(mid, 2),
        "pred": col(pred, 2),
        # contributions in tenths of GBP/MWh (integers keep the file small); the page divides by 10
        "hour_eff10": col(hour_eff * 10, 0),
        "contrib10": {c: col(contrib[c] * 10, 0) for c in S.COLS},
        "fair": col(fair, 1), "buy_below": col(buy_below, 1), "sell_above": col(sell_above, 1),
        "pos_s": pos_s[keep].astype(int).tolist(), "pos_l": pos_l[keep].astype(int).tolist(),
        "pnl_s": col(pnl(pos_s), 0), "pnl_l": col(pnl(pos_l), 0),
    }
    with open(OUT, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"{keep.sum():,} hours, {len(refits)} refits -> {OUT} ({os.path.getsize(OUT) // 1024} KB)")


if __name__ == "__main__":
    main()
