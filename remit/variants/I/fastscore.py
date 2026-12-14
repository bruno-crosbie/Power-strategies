"""Fast replica of harness.evaluate.score (same rules: entry/held window, 50 MW cap, daily loss limit, costs),
used only for the walk-forward grid inside 2021-23. Final reported numbers always come from the real harness."""
import numpy as np, pandas as pd
D = __import__("os").environ.get("REMIT_DATA", __import__("os").environ.get("REMIT_DATA", "/mnt/project-files/remit/data")) + "/"
_h = None; _ev = None
def _load():
    global _h, _ev
    if _h is None:
        x = pd.read_parquet(D + "hh_features.parquet", columns=["t", "mid", "baseline"]).dropna().set_index("t").sort_index()
        _h = (x.index, (x.mid - x.baseline).values)
        _ev = pd.read_parquet(D + "events.parquet", columns=["mrid", "publishTime", "eventEndTime"]).set_index("mrid")
    return _h, _ev

def fast_score(trades, a, b, cost=2.0, slippage=0.0, max_open=50.0, daily_loss=10_000.0):
    (idx, edge), ev = _load()
    t = trades.join(ev, on="mrid", how="inner")
    t = t[(t.publishTime >= a) & (t.publishTime < b) & (t.size_mw != 0)].sort_values("publishTime", kind="stable")
    if t.empty: return {"trades": 0, "pnl_gbp": 0.0, "gbp_per_mwh": 0.0}
    entry = (t.publishTime + pd.Timedelta("15min")).dt.ceil("30min")
    end = np.minimum(entry + pd.to_timedelta(np.clip(t.horizon_h.values, 0.5, 12), unit="h"),
                     t.eventEndTime.fillna(entry + pd.Timedelta("12h")))
    i0 = idx.searchsorted(entry); i1 = idx.searchsorted(end)
    day = entry.dt.tz_convert("Europe/London").dt.date.values
    open_mw = np.zeros(len(idx)); day_pnl = {}; pnl_l = []; mwh_l = []
    for k, (s0, s1, sz, d) in enumerate(zip(i0, i1, t.size_mw.values, day)):
        if s1 <= s0: continue
        if day_pnl.get(d, 0) <= -daily_loss: continue
        room = max_open - open_mw[s0:s1].max()
        size = float(np.sign(sz) * min(abs(sz), max(room, 0)))
        if size == 0: continue
        open_mw[s0:s1] += abs(size)
        per = float(np.mean(np.sign(size) * edge[s0:s1])) - cost - slippage
        mwh = abs(size) * 0.5 * (s1 - s0); pnl = per * mwh
        day_pnl[d] = day_pnl.get(d, 0) + pnl; pnl_l.append(pnl); mwh_l.append(mwh)
    if not pnl_l: return {"trades": 0, "pnl_gbp": 0.0, "gbp_per_mwh": 0.0}
    P, M = np.sum(pnl_l), np.sum(mwh_l)
    return {"trades": len(pnl_l), "pnl_gbp": round(P), "gbp_per_mwh": round(P / M, 2)}
