"""Shared scorer. Every variant hands in a trade list; this file alone decides P&L, so variants compete fairly.

trades: DataFrame with columns
    mrid      : REMIT event id (from events.parquet)
    size_mw   : MW bought (>0 long, <0 short)
    horizon_h : hours of delivery held from entry (0.5 to 12)
Rules applied here (variants cannot change them):
    entry   = first half-hour starting at least 15 minutes after the message publishTime
    held    = half-hours from entry up to min(entry + horizon, event end)
    P&L/MWh = settled MID price - shared baseline price - cost (GBP 2/MWh, plus optional slippage)
    limits  = max 50 MW open at any half-hour (later trades trimmed), daily loss limit GBP 10,000 (no new trades that day after)
"""
import numpy as np, pandas as pd
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
PERIODS = {"train": ("2021-01-01", "2024-01-01"), "val": ("2024-01-01", "2025-01-01"), "test": ("2025-01-01", "2026-12-01"), "live": ("2026-12-01", "2030-01-01")}
_hh = {}; _ev = None
def _load(price="mid"):
    global _ev
    if price not in _hh:
        x = pd.read_parquet(D + "hh_features.parquet", columns=["t", price, "baseline"]).dropna().set_index("t").sort_index()
        _hh[price] = x.rename(columns={price: "mid"})
        _ev = pd.read_parquet(D + "events.parquet").set_index("mrid")
    return _hh[price], _ev

def score(trades, period, cost=2.0, slippage=0.0, max_open=50.0, daily_loss=10_000.0, return_trades=False, price="mid"):
    """Optional trade columns: signal_time (UTC, overrides the event publishTime, e.g. for a later revision),
    end_time (overrides eventEndTime). price="ssp" values the held half-hours at the system price instead of MID."""
    hh, ev = _load(price)
    a, b = PERIODS[period]
    t = trades.copy()
    if "signal_time" in t:
        t["publishTime"] = pd.to_datetime(t.signal_time, utc=True)
        t["eventEndTime"] = pd.to_datetime(t["end_time"], utc=True) if "end_time" in t else pd.NaT
        t = t[t.mrid.isin(ev.index) | True]
    else:
        t = t.join(ev[["publishTime", "eventEndTime"]], on="mrid", how="inner")
    t = t[(t.publishTime >= a) & (t.publishTime < b) & (t.size_mw != 0)].sort_values("publishTime")
    open_mw = pd.Series(0.0, index=hh.index); rows = []; day_pnl = {}
    for r in t.itertuples():
        entry = (r.publishTime + pd.Timedelta("15min")).ceil("30min")
        end = min(entry + pd.Timedelta(hours=float(np.clip(r.horizon_h, 0.5, 12))), r.eventEndTime if pd.notna(r.eventEndTime) else entry + pd.Timedelta("12h"))
        idx = hh.index[(hh.index >= entry) & (hh.index < end)]
        if len(idx) == 0: continue
        d = entry.tz_convert("Europe/London").date()
        if day_pnl.get(d, 0) <= -daily_loss: continue
        room = max_open - open_mw.loc[idx].max()
        size = float(np.sign(r.size_mw) * min(abs(r.size_mw), max(room, 0)))
        if size == 0: continue
        open_mw.loc[idx] += abs(size)
        edge = (hh.loc[idx, "mid"] - hh.loc[idx, "baseline"]).values
        per_mwh = float(np.mean(np.sign(size) * edge)) - cost - slippage
        mwh = abs(size) * 0.5 * len(idx)
        pnl = per_mwh * mwh
        day_pnl[d] = day_pnl.get(d, 0) + pnl
        rows.append({"mrid": r.Index if False else r.mrid, "entry": entry, "hh": len(idx), "size_mw": size, "mwh": mwh, "gbp_per_mwh": per_mwh, "pnl": pnl})
    tr = pd.DataFrame(rows)
    if tr.empty:
        res = {"period": period, "trades": 0, "pnl_gbp": 0.0}
        return (res, tr) if return_trades else res
    days = pd.Series(day_pnl); days.index = pd.to_datetime(days.index)
    alld = pd.Series(0.0, index=pd.date_range(a, pd.Timestamp(b) - pd.Timedelta("1D"))); alld.loc[days.index] = days.values
    cum = alld.cumsum()
    res = {"period": period, "trades": len(tr), "pnl_gbp": round(tr.pnl.sum()), "gbp_per_mwh": round(tr.pnl.sum() / tr.mwh.sum(), 2),
           "hit_rate": round(float((tr.pnl > 0).mean()), 3), "sharpe_ann": round(float(alld.mean() / alld.std() * np.sqrt(365)), 2) if alld.std() > 0 else 0.0,
           "max_drawdown_gbp": round(float((cum - cum.cummax()).min())), "worst_day_gbp": round(float(alld.min())),
           "cost_gbp_per_mwh": cost, "slippage_gbp_per_mwh": slippage}
    return (res, tr) if return_trades else res

def event_targets(horizon_h=6.0, latency_min=15, price="mid"):
    """Per-event training target: mean (MID - baseline) over the half-hours a long trade would hold.
    Only use rows whose publishTime is inside the period you are training on."""
    hh, ev = _load(price)
    e = ev[ev.publishTime.notna()].copy()
    entry = (e.publishTime + pd.Timedelta(minutes=latency_min)).dt.ceil("30min")
    end = pd.concat([entry + pd.Timedelta(hours=horizon_h), e.eventEndTime.fillna(entry + pd.Timedelta("12h"))], axis=1).min(axis=1)
    edge = (hh.mid - hh.baseline)
    cs = edge.cumsum(); n = pd.Series(1, index=edge.index).cumsum()
    i0 = hh.index.searchsorted(entry); i1 = hh.index.searchsorted(end)
    ok = i1 > i0
    s = np.where(ok, cs.values[np.maximum(i1 - 1, 0)] - np.where(i0 > 0, cs.values[np.maximum(i0 - 1, 0)], 0), np.nan)
    k = np.where(ok, i1 - i0, np.nan)
    return pd.DataFrame({"target_gbp_mwh": s / k, "n_hh": k, "entry": entry}, index=e.index)
