"""Baseline weather fade (no machine learning) and the numbers the dashboard shows.

Rule, per delivery hour, decided at 09:00 UK on D-1:
  wind forecast in the bottom 10% and models disagree more than usual -> SELL day-ahead, buy back intraday
  wind forecast in the top 10%    and models disagree more than usual -> BUY day-ahead, sell back intraday
P&L (£) = position × (intraday MID − day-ahead price) × MW − cost × MW.

The hold-out period (after VALID_END) is not evaluated here on purpose: it is kept untouched for the
final test of whichever model we pick.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import (COST_GBP_MWH, COST_STRESS_GBP_MWH, DAILY_LOSS_LIMIT_GBP, DISAGREE_ABOVE_MEDIAN,
                    EXTREME_PCT, POSITION_MW, TRAIN_END, VALID_END)


def period(day: pd.Series) -> pd.Series:
    return np.where(day <= pd.Timestamp(TRAIN_END), "train",
                    np.where(day <= pd.Timestamp(VALID_END), "validation", "holdout"))


def baseline_positions(df: pd.DataFrame) -> pd.Series:
    unsure = df.disagree > df.disagree_median if DISAGREE_ABOVE_MEDIAN else True
    pos = np.where((df.wind_pct <= EXTREME_PCT) & unsure, -1, 0)
    pos = np.where((df.wind_pct >= 1 - EXTREME_PCT) & unsure, 1, pos)
    return pd.Series(pos, index=df.index)


def apply_loss_limit(t: pd.DataFrame) -> pd.Series:
    """Stop trading a delivery day's remaining hours once that day's loss passes the limit."""
    keep = pd.Series(True, index=t.index)
    for _, g in t[t.position != 0].groupby("delivery_day"):
        running = g.pnl.cumsum().shift(fill_value=0)
        keep.loc[g.index[running < -DAILY_LOSS_LIMIT_GBP]] = False
    return keep


def pnl(df: pd.DataFrame, pos: pd.Series, exit_col="mid", cost=COST_GBP_MWH) -> pd.DataFrame:
    t = df[["hour", "delivery_day", "hour_uk", "month", "wind_pct", "da", exit_col]].copy()
    t["position"] = pos
    t = t.dropna(subset=[exit_col])
    t["pnl"] = np.where(t.position != 0, t.position * (t[exit_col] - t.da) * POSITION_MW - cost * POSITION_MW, 0.0)
    t.loc[~apply_loss_limit(t), ["position", "pnl"]] = 0
    t["period"] = period(t.delivery_day)
    return t


def stats(t: pd.DataFrame) -> dict:
    traded = t[t.position != 0]
    daily = t.groupby("delivery_day").pnl.sum()
    equity = daily.cumsum()
    mwh = len(traded) * POSITION_MW
    return {
        "pnl_gbp": round(float(traded.pnl.sum()), 0),
        "trades": int(len(traded)),
        "days_traded": int(traded.delivery_day.nunique()),
        "gbp_per_mwh": round(float(traded.pnl.sum() / mwh), 2) if mwh else 0.0,
        "hit_rate": round(float((traded.pnl > 0).mean()), 3) if len(traded) else 0.0,
        "sharpe": round(float(daily.mean() / daily.std() * np.sqrt(365)), 2) if daily.std() > 0 else 0.0,
        "max_drawdown_gbp": round(float((equity - equity.cummax()).min()), 0) if len(equity) else 0.0,
    }


def breakdown(t: pd.DataFrame, by: str) -> list[dict]:
    traded = t[t.position != 0]
    g = traded.groupby(by).agg(pnl=("pnl", "sum"), trades=("pnl", "size"), wins=("pnl", lambda x: (x > 0).mean()))
    return [{"key": str(k), "pnl": round(float(r.pnl), 0), "trades": int(r.trades), "hit": round(float(r.wins), 3)}
            for k, r in g.iterrows()]


def run(df: pd.DataFrame) -> dict:
    seen = df[period(df.delivery_day) != "holdout"].copy()
    pos = baseline_positions(seen)
    base = pnl(seen, pos)
    stress_cost = pnl(seen, pos, cost=COST_STRESS_GBP_MWH)
    stress_sip = pnl(seen, pos, exit_col="sip")
    base["side"] = np.where(base.position > 0, "long (windy)", np.where(base.position < 0, "short (calm)", ""))
    base["bucket"] = pd.cut(base.wind_pct, [0, .05, .10, .90, .95, 1.0], include_lowest=True,
                            labels=["0-5%", "5-10%", "10-90%", "90-95%", "95-100%"]).astype(str)
    base["ym"] = base.delivery_day.dt.strftime("%Y-%m")

    # Thesis check: does the market over-price extremes? Average spread (intraday − day-ahead) and
    # how the wind forecast moved afterwards, by how extreme this morning's forecast was. All hours, no rule.
    deciles = pd.cut(seen.wind_pct, np.linspace(0, 1, 11), include_lowest=True, labels=False)
    thesis = (seen.assign(d=deciles, revision=seen.wind_latest - seen.wind_fc)
                  .groupby("d").agg(spread=("spread", "mean"), revision=("revision", "mean"),
                                    da=("da", "mean"), n=("spread", "size")))
    always_long = pnl(seen, pd.Series(1, index=seen.index))

    daily = base.groupby(["delivery_day", "period"]).pnl.sum().reset_index()
    daily["equity"] = daily.pnl.cumsum()
    recent = base[base.position != 0].tail(40)

    return {
        "summary": {p: stats(base[base.period == p]) for p in ["train", "validation"]} | {"all": stats(base)},
        "stress": {"cost_5": stats(stress_cost), "exit_at_imbalance": stats(stress_sip)},
        "benchmarks": {"always_long_da": stats(always_long), "never_trade": {"pnl_gbp": 0}},
        "equity": [{"day": d.strftime("%Y-%m-%d"), "equity": round(float(e), 0), "period": p}
                   for d, e, p in zip(daily.delivery_day, daily.equity, daily.period)],
        "by_hour": breakdown(base, "hour_uk"),
        "by_month": breakdown(base, "ym"),
        "by_side": breakdown(base, "side"),
        "by_bucket": breakdown(base, "bucket"),
        "thesis": [{"decile": int(i) + 1, "spread": round(float(r.spread), 2), "revision": round(float(r.revision), 4),
                    "da": round(float(r.da), 1), "n": int(r.n)} for i, r in thesis.iterrows()],
        "recent_trades": [{"hour": h.tz_convert("Europe/London").strftime("%Y-%m-%d %H:%M"), "side": s,
                           "wind_pct": round(float(w), 3), "da": round(float(a), 2), "mid": round(float(m), 2),
                           "pnl": round(float(p), 0)}
                          for h, s, w, a, m, p in zip(recent.hour, recent.side, recent.wind_pct, recent.da,
                                                      recent.mid, recent.pnl)][::-1],
        "coverage": {"first_day": seen.delivery_day.min().strftime("%Y-%m-%d"),
                     "last_day": seen.delivery_day.max().strftime("%Y-%m-%d"), "hours": int(len(seen))},
    }
