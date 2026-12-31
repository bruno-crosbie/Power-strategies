"""Build the imbalance strategy web page: docs/imbalance.html (served by GitHub Pages)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import features
import harness
from config import COST_PER_MWH, MAX_MW, RESULTS, ROOT, SLIPPAGE_STRESS, VALID_END

PAGE = ROOT.parent / "docs" / "imbalance.html"
CHOSEN = "linear_niv"
SURVIVORS = ["linear_niv", "lgbm_recent"]
LABEL = {"linear_niv": "Linear NIV", "lgbm_recent": "LightGBM, recent data", "lgbm_main": "LightGBM, full history",
         "forecast_error": "Forecast error", "tail_hunter": "Tail hunter", "persistence": "Persistence (baseline)",
         "shape": "Half-hour shape (baseline)"}


def trades(name, period):
    p = RESULTS / "variants" / f"{name}_{period}.parquet"
    return pd.read_parquet(p) if p.exists() else None


def daily_curve(names):
    out = {}
    for n in names:
        t = pd.concat([x for x in (trades(n, "valid"), trades(n, "test")) if x is not None])
        d = t.groupby(t.start.dt.tz_convert("Europe/London").dt.strftime("%Y-%m-%d")).pnl.sum().cumsum()
        out[n] = [[k, round(float(v))] for k, v in d.items()]
    return out


def cost_curve(names):
    costs = np.arange(0, 5.01, 0.5)
    out = {}
    for n in names:
        t = trades(n, "test")
        mwh = (t.pos.abs() * 0.5).sum()
        gross = (t.pos * 0.5 * t.spread).sum()
        out[n] = {"points": [[float(c), round(float(gross - mwh * c))] for c in costs],
                  "breakeven": round(float(gross / mwh), 2) if mwh else None}
    return out


def where_value(name):
    t = trades(name, "test")
    t = t[t.pos != 0].copy()
    loc = t.start.dt.tz_convert("Europe/London")
    by_hour = t.groupby(loc.dt.hour).pnl.sum().reindex(range(24), fill_value=0)
    by_month = t.groupby(loc.dt.strftime("%Y-%m")).pnl.sum()
    t["side"] = np.where(t.pos > 0, "Long (bet system short)", "Short (bet system long)")
    t["state"] = np.where(t.niv > 0, "System was short", "System was long")
    grid = t.pivot_table(index="side", columns="state", values="pnl", aggfunc=["sum", "count"]).fillna(0)
    cells = [{"side": s, "state": c, "pnl": round(float(grid[("sum", c)][s])), "n": int(grid[("count", c)][s])}
             for s in grid.index for c in grid["sum"].columns]
    big = t.spread.abs() > 50
    return {"hour": [round(float(v)) for v in by_hour], "month": [[k, round(float(v))] for k, v in by_month.items()],
            "grid": cells, "spike_share": round(float(t.pnl[big].sum() / t.pnl.sum()), 2) if t.pnl.sum() else None,
            "spike_trades": int(big.sum()), "n": int(len(t)),
            "spike_pnl": round(float(t.pnl[big].sum())), "calm_pnl": round(float(t.pnl[~big].sum()))}


def coefficients():
    df = features.load()
    v = harness.load_variant(harness.VARIANT_DIR / f"{CHOSEN}.py")
    tr = df[(df.start < VALID_END) & df.spread.notna()]
    v.fit(tr)
    lr = v.m[-1]
    names = ["Last settled NIV", "NIV, last 2 h", "NESO indicated imbalance", "SIP - MID, last 2 h",
             "Wind outturn - forecast, last 2 h", "Demand outturn - forecast, last 2 h", "Time of day (sin)", "Time of day (cos)"]
    return sorted([[n, round(float(c), 3)] for n, c in zip(names, lr.coef_[0])], key=lambda x: -abs(x[1]))


def live(name="live_trades.csv"):
    p = RESULTS / name
    t = pd.read_csv(p, parse_dates=["start", "decided_at"]) if p.exists() else []
    if not len(t):
        return None
    s = t[t.pnl.notna()]
    return {"decisions": int(len(t)), "trades": int((t.pos != 0).sum()), "settled": int(((s.pos != 0)).sum()),
            "pnl": round(float(s.pnl.sum()), 1),
            "curve": [[r.start.strftime("%Y-%m-%d %H:%M"), round(float(v), 1)] for r, v in zip(s.itertuples(), s.pnl.cumsum())],
            "recent": [{"period": r.start.tz_convert("Europe/London").strftime("%a %d %b %H:%M"), "pos": round(float(r.pos), 1),
                        "p": round(float(r.p_short), 2), "mid": None if pd.isna(r.mid) else round(float(r.mid), 2),
                        "sip": None if pd.isna(r.sip) else round(float(r.sip), 2), "pnl": None if pd.isna(r.pnl) else round(float(r.pnl), 1)}
                       for r in t[t.pos != 0].tail(25).iloc[::-1].itertuples()],
            "last_run": t.decided_at.max().strftime("%a %d %b %H:%M UTC")}


def live_against(name, label):
    """Current model against another version, only on half-hours that both decided and that have settled."""
    a, b = RESULTS / "live_trades.csv", RESULTS / name
    if not a.exists() or not b.exists():
        return None
    s = pd.read_csv(b, parse_dates=["start"])
    if not len(s):
        return None
    m = pd.read_csv(a, parse_dates=["start"]).merge(s, on="start", suffixes=("", "_new")).dropna(subset=["pnl", "pnl_new"])

    def row(pos, pnl):
        n = int((pos != 0).sum())
        stress = pnl - pos.abs() * 0.5 * SLIPPAGE_STRESS
        return {"pnl": round(float(pnl.sum())), "stress": round(float(stress.sum())), "trades": n,
                "hit": round(100 * float((pnl[pos != 0] > 0).mean())) if n else None}
    return {"since": s.start.min().tz_convert("Europe/London").strftime("%d %b %Y %H:%M"), "n": int(len(m)), "recent": live(name)["recent"][:10],
            "rows": [{"label": "Current model", **row(m.pos, m.pnl)}, {"label": label, **row(m.pos_new, m.pnl_new)}]}


def build():
    valid = json.loads((RESULTS / "leaderboard_valid.json").read_text())
    test = {r["name"]: r for r in json.loads((RESULTS / "leaderboard_test.json").read_text())}
    dec = json.loads((RESULTS / "swarm_decisions.json").read_text())
    status = {**{k: ("Kept", v) for k, v in dec["kept"].items()}, **{k: ("Cut", v) for k, v in dec["cut"].items()},
              **{k: ("Baseline", v) for k, v in dec["baselines"].items()}}
    board = [{**r, "label": LABEL.get(r["name"], r["name"]), "status": status.get(r["name"], ("", ""))[0],
              "why": status.get(r["name"], ("", ""))[1], "test": test.get(r["name"])} for r in valid]
    D = {"updated": datetime.now(timezone.utc).strftime("%a %d %b %Y %H:%M UTC"), "board": board, "rule": dec["rule"],
         "chosen": CHOSEN, "chosen_label": LABEL[CHOSEN], "headline": test[CHOSEN], "labels": LABEL,
         "curves": daily_curve(SURVIVORS), "test_start": str(VALID_END.date()), "costs": cost_curve(SURVIVORS),
         "where": where_value(CHOSEN), "coefs": coefficients(), "live": live(), "live_solar": live_against("live_trades_solar.csv", "With solar inputs"),
         "live_weather": live_against("live_trades_weather.csv", "With weather engine"),
         "cost": COST_PER_MWH, "stress": SLIPPAGE_STRESS, "max_mw": MAX_MW}
    html = TEMPLATE.replace("__DATA__", json.dumps(D))
    PAGE.write_text(html)
    print("wrote", PAGE)


TEMPLATE = (ROOT / "page_template.html").read_text() if (ROOT / "page_template.html").exists() else ""

if __name__ == "__main__":
    build()
