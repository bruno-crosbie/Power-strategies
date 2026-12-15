"""Daily paper trading of the adaptive rolling strategy (lab tab "Rolling ML", step 5 defaults).

Run once a day in the evening (UTC), on day D-1:
  1. Re-download the last 50 days of Elexon data (system prices, APX MID, WINDFOR and NDF vintages), rebuild the
     13 inputs with the same timing rules as build_dataset.py and merge them with the history in
     docs/lab/data/rolling.json (to 13 Dec 2026) and results/live_features.parquet (after that).
  2. Settle every frozen day whose 48 half-hours all have a final SIP and MID: positions from the frozen model,
     P&L = pos * 0.5 h * (SIP - MID) - £1/MWh * MWh. The backtest P&L of the same day, recomputed on today's data,
     is stored next to it as a check.
  3. Run the 165 candidates of the step 3 surface (training window x ridge penalty, other settings at their
     defaults) and the adaptive layer (follow the leader, 180-day Sharpe score, monthly decisions, margin 0.25 sd).
     The layer's choice for day D uses P&L up to D-2; the chosen candidate's model is its latest weekly refit,
     trained on days up to D-2. Choice and model are frozen in results/live_state.json before day D starts.
  4. Write docs/lab/data/rolling_live.json for the lab page.
"""
from __future__ import annotations

import base64
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))
sys.path.append(str(REPO / "imbalance"))       # imbalance/config.py, needed by imbalance/data.py
from build_dataset import FEATURES, build  # noqa: E402
from engine import Cfg, Data, adaptive, run  # noqa: E402

spec = importlib.util.spec_from_file_location("imb_data", REPO / "imbalance" / "data.py")
imb = importlib.util.module_from_spec(spec); spec.loader.exec_module(imb)

FEATS = [f for f, _, _ in FEATURES]
RES = ROOT / "results"; RES.mkdir(exist_ok=True)
STATE, LEDGER, LIVEF = RES / "live_state.json", RES / "live_ledger.csv", RES / "live_features.parquet"
WEB = REPO / "docs/lab/data/rolling_live.json"
WINDOWS = [7, 14, 21, 30, 45, 60, 90, 120, 180, 270, 365, 540, 730, 1095, 0]
ALPHAS = [0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1, 3, 10, 30, 100]
META = dict(lookback=180, score="sharpe", rule="leader", margin=0.25, every=30)


def history() -> pd.DataFrame:
    """Rows of docs/lab/data/rolling.json (the same int16 data the page uses)."""
    J = json.loads((REPO / "docs/lab/data/rolling.json").read_text())
    dec = lambda b64, sc: np.where((q := np.frombuffer(base64.b64decode(b64), "<i2")) == -32768, np.nan, q * sc)
    df = pd.DataFrame({"start": pd.date_range(pd.Timestamp(J["day0"], unit="ms", tz="UTC"), periods=J["rows"], freq="30min")})
    for f in J["feats"]: df[f["id"]] = dec(f["data"], f["scale"])
    df["spread"] = dec(J["spread"]["data"], J["spread"]["scale"])
    return df


def fresh(hist_end: pd.Timestamp, now: pd.Timestamp) -> pd.DataFrame:
    """Inputs for every half-hour from hist_end to the end of tomorrow, from the last 50 days of raw data."""
    a = min(hist_end, now.floor("D") - pd.Timedelta(days=10)) - pd.Timedelta(days=45)
    b = now.floor("D") + pd.Timedelta(days=2)
    S = imb.SOURCES
    sp, md, wf, nd = S["system_prices"](a, b), S["mid"](a, b), S["windfor"](a, b), S["ndf"](a, b)
    sp = sp[["start", "sip", "niv"]].drop_duplicates("start", keep="last")
    md = md[md.mid_vol > 0][["start", "mid"]].drop_duplicates("start", keep="last")
    wf = wf.assign(value=wf.value / 1000).drop_duplicates(["publish", "target"], keep="last")
    nd = nd.assign(value=nd.value / 1000).drop_duplicates(["publish", "target"], keep="last")
    start = max(hist_end, now.floor("D") - pd.Timedelta(days=10))
    out = build((sp, md, wf, nd), start=start, end=b)
    return out[["start"] + FEATS + ["spread"]]


def main():
    now = pd.Timestamp.now(tz="UTC")
    hist = history(); hist_end = hist.start.max() + pd.Timedelta(minutes=30)
    new = fresh(hist_end, now)
    old = pd.read_parquet(LIVEF) if LIVEF.exists() else new.iloc[:0]
    for f in (hist, new, old): f["start"] = pd.to_datetime(f["start"], utc=True).astype("datetime64[ns, UTC]")
    live = pd.concat([old[~old.start.isin(new.start)], new]).sort_values("start")
    live = live[live.start >= hist_end].reset_index(drop=True)
    live.to_parquet(LIVEF)
    tomorrow = now.floor("D") + pd.Timedelta(days=1)
    df = pd.concat([hist, live], ignore_index=True)
    df["start"] = df["start"].astype("datetime64[ns, UTC]")
    grid = pd.DataFrame({"start": pd.date_range(df.start.min(), tomorrow + pd.Timedelta(days=1), freq="30min", inclusive="left").astype("datetime64[ns, UTC]")})
    df = grid.merge(df, on="start", how="left")
    D = Data(df)
    dT = D.D - 1                                            # index of tomorrow, the day being decided
    complete = [d for d in range(D.D) if np.isfinite(D.s[D.row0[d]:D.row0[d + 1]]).sum() >= 47]
    last_complete = max(complete)

    state = json.loads(STATE.read_text()) if STATE.exists() else {"pending": {}, "started": str(tomorrow.date())}
    ledger = pd.read_csv(LEDGER) if LEDGER.exists() else pd.DataFrame()

    # ---- candidates and adaptive layer on all data
    cfgs = [Cfg(window=w if w else 100000, alpha=a) for w in WINDOWS for a in ALPHAS]
    runs = [run(D, c) for c in cfgs]
    P = np.array([r[0] for r in runs])
    P[:, last_complete + 1:] = 0                            # days not yet settled carry no P&L
    out, choice, switches = adaptive(P, D.first, **META)

    # ---- settle frozen days
    for day, fz in sorted(state["pending"].items()):
        d = D.days.get_loc(pd.Timestamp(day, tz="UTC"))
        if d > last_complete: continue
        a, e = D.row0[d], D.row0[d + 1]
        X = np.clip(np.nan_to_num(D.X[a:e]), np.array(fz["lo"]), np.array(fz["hi"]))
        pred = fz["b0"] + X @ np.array(fz["beta"]); c = Cfg()
        mag = np.abs(pred); ok = D.ok[a:e]
        pos = np.where(ok & (mag >= c.theta), np.sign(pred) * c.mw * np.minimum(1, mag / c.full), 0)
        s = np.nan_to_num(D.s[a:e]); pnl = pos * 0.5 * s - c.cost * np.abs(pos) * 0.5
        row = {"date": day, "window": fz["window"], "alpha": fz["alpha"], "refit": fz["refit"], "decided_at": fz["decided_at"],
               "pnl": round(float(pnl.sum()), 2), "mwh": round(float(np.abs(pos).sum() * 0.5), 1), "trades": int((pos != 0).sum()),
               "hits": int((pos * s > 0).sum()), "backtest_pnl": round(float(out[d]), 2), "switched": fz["switched"]}
        ledger = pd.concat([ledger, pd.DataFrame([row])], ignore_index=True)
        del state["pending"][day]
    if len(ledger): ledger.drop_duplicates("date", keep="last").sort_values("date").to_csv(LEDGER, index=False)

    # ---- decide and freeze tomorrow
    k = int(choice[dT]); w, al = cfgs[k].window, cfgs[k].alpha
    fits = runs[k][2]; r, b0, bs, beta, mu, sd = [f for f in fits if f[0] <= dT][-1]
    c = Cfg(); lo, hi = mu - c.xclip * sd, mu + c.xclip * sd
    prev = state.get("held")
    state["pending"][str(tomorrow.date())] = {
        "window": int(w if w < 100000 else 0), "alpha": al, "refit": str(D.days[r].date()), "decided_at": now.strftime("%Y-%m-%dT%H:%MZ"),
        "b0": float(b0), "beta": beta.tolist(), "lo": lo.tolist(), "hi": hi.tolist(), "bs": bs.tolist(),
        "switched": bool(prev is not None and prev != [int(w if w < 100000 else 0), al]),
    }
    state["held"] = [int(w if w < 100000 else 0), al]
    state["last_run"] = now.strftime("%Y-%m-%dT%H:%MZ")
    STATE.write_text(json.dumps(state, indent=1))

    # ---- page data
    next_dec = D.first + ((dT - D.first) // META["every"] + 1) * META["every"]
    tail = range(max(D.first, last_complete - 180), last_complete + 1)
    web = {
        "updated": state["last_run"], "started": state["started"], "meta": META,
        "held": {"window": state["held"][0], "alpha": state["held"][1], "for_day": str(tomorrow.date()), "refit": str(D.days[r].date()),
                 "bs": [round(v, 3) for v in bs.tolist()], "next_decision": str((D.days[0] + pd.Timedelta(days=int(next_dec))).date())},
        "ledger": ledger.to_dict("records") if len(ledger) else [],
        "backtest": {"days": [str(D.days[d].date()) for d in tail], "pnl": [round(float(out[d]), 1) for d in tail],
                     "window": [int(cfgs[choice[d]].window if cfgs[choice[d]].window < 100000 else 0) if choice[d] >= 0 else None for d in tail]},
        "switches": [{"date": str(D.days[d].date()), "from": [cfgs[f].window if cfgs[f].window < 100000 else 0, cfgs[f].alpha] if f >= 0 else None,
                      "to": [cfgs[t].window if cfgs[t].window < 100000 else 0, cfgs[t].alpha]} for d, f, t in switches[-12:]],
        "last_complete": str(D.days[last_complete].date()),
    }
    WEB.write_text(json.dumps(web, separators=(",", ":")))
    print(f"held for {tomorrow.date()}: window {state['held'][0] or 'all'} d, alpha {state['held'][1]} (refit {D.days[r].date()}); "
          f"settled days {len(ledger)}; last complete day {D.days[last_complete].date()}")


if __name__ == "__main__":
    main()
