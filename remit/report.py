"""Build the REMIT strategy web page docs/remit.html (served by GitHub Pages) from results/."""
import json, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parent
RES = ROOT / "results"
PAGE = ROOT.parent / "docs" / "remit.html"
SURV = {"E": "Tight-system filter", "I": "Robust outage-only ML"}

def load(name):
    p = RES / name
    if not p.exists() or p.stat().st_size < 5: return pd.DataFrame()
    t = pd.read_csv(p)
    if "entry" in t: t["entry"] = pd.to_datetime(t.entry, utc=True)
    return t

def curve(t):
    if t.empty: return []
    d = t.groupby(t.entry.dt.tz_convert("Europe/London").dt.strftime("%Y-%m-%d")).pnl.sum().cumsum()
    return [[k, round(float(v))] for k, v in d.items()]

def where(t):
    if t.empty: return {}
    t = t.copy()
    t["size_band"] = pd.cut(t.lost_mw, [0, 200, 500, 800, 1e6], labels=["<200 MW", "200-500 MW", "500-800 MW", "800 MW+"], right=False)
    t["margin_band"] = pd.cut(t.margin_fc, [-1e9, 3000, 5000, 8000, 1e9], labels=["< 3 GW", "3-5 GW", "5-8 GW", "8 GW+"])
    t["hour"] = t.entry.dt.tz_convert("Europe/London").dt.hour
    fuel = t.fuelType.fillna("Other").replace({"Fossil Gas": "Gas", "Fossil Hard coal": "Coal", "Hydro Pumped Storage": "Pumped storage"})
    g = lambda s: [[str(k), round(float(v)), int(n)] for (k, v), n in zip(t.groupby(s, observed=True).pnl.sum().items(), t.groupby(s, observed=True).size())]
    return {"fuel": g(fuel), "size": g("size_band"), "margin": g("margin_band"),
            "hour": [round(float(t[t.hour == h].pnl.sum())) for h in range(24)]}

def recent(t):
    if t.empty: return []
    t = t.sort_values("entry", ascending=False).head(25)
    return [{"entry": r.entry.tz_convert("Europe/London").strftime("%a %d %b %H:%M"), "unit": r.affectedUnit, "fuel": r.fuelType,
             "mw_lost": round(float(r.lost_mw)), "size": r.size_mw, "hh": int(r.hh), "gbp_mwh": round(float(r.gbp_per_mwh), 2), "pnl": round(float(r.pnl))}
            for r in t.itertuples()]

def build():
    bt = json.loads((RES / "backtest.json").read_text())
    state = json.loads((RES / "live_state.json").read_text()) if (RES / "live_state.json").exists() else {}
    live = {}
    for k in SURV:
        s = json.loads((RES / f"live_summary_{k}.json").read_text()) if (RES / f"live_summary_{k}.json").exists() else {}
        t = load(f"live_trades_{k}.csv")
        live[k] = {"summary": s, "curve": curve(t), "recent": recent(t)}
    hist = {"E": pd.concat([load("trades_E_val.csv"), load("trades_E_test.csv")]), "I": load("trades_I_val.csv")}
    D = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%a %d %b %Y %H:%M UTC"), "last_run": state.get("last_run_utc"),
         "board": bt["board"], "summary": bt["summary"], "periods": bt["periods"], "names": SURV, "live": live,
         "hist_curve": {k: curve(v) for k, v in hist.items()}, "where": {k: where(v) for k, v in hist.items()},
         "where_live": {k: where(load(f"live_trades_{k}.csv")) for k in SURV}}
    PAGE.write_text((ROOT / "page_template.html").read_text().replace("__DATA__", json.dumps(D, default=float)))
    print("wrote", PAGE)

if __name__ == "__main__":
    build()
