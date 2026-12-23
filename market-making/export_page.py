"""Writes the data files of the page docs/market-making/ from data/ and results/.  Run after run.py all and fairness.py."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine import LEADS, RULES, play_day
from maker.fair_price import GROUPS
from maker.quoting import ReferenceMaker
from run import FIRST, ROOT, load, sessions, MAKER, TRADER
from forecasts import EPOCH, HIDDEN, months
from trader.reference import ReferenceTrader

WEB = ROOT.parent / "docs/market-making/data"
SHOWN = ["mid_last", "sip_last", "niv_last", "wind_fc", "demand_fc", "outage"]


def pack(a, scale, dtype="<i2"):
    a = np.asarray(a, float); lo = np.iinfo(dtype).min
    q = np.where(np.isfinite(a), np.clip(np.rint(np.nan_to_num(a) / scale), lo + 1, -lo - 1), lo).astype(dtype)
    return {"scale": scale, "type": dtype[1:], "data": base64.b64encode(q.tobytes()).decode()}


def block(S):
    cat = lambda i: np.concatenate([s[i].ravel() for s in S])
    return {"days": [s[0] for s in S], "slot0": [s[1] for s in S], "len": [len(s[2]) for s in S], "sip": pack(cat(2), .01, "<i4"), "unc": pack(cat(3), .1),
            "maker": pack(cat(4), .1), "trader": pack(cat(5), .1), "ref": pack(cat(6), .1)}


def pick(S, daily):
    """Days for the animations: extremes and ordinary days, with the reason each was chosen."""
    peak = pd.Series({s[0]: np.nanmax(s[2]) for s in S}); low = pd.Series({s[0]: np.nanmin(s[2]) for s in S}); out = {}
    def add(day, why): out.setdefault(day, why)
    for y in ("2022", "2023", "2024", "2025", "2026"):
        k = [d for d in daily.index if d[:4] == y]; q = daily.loc[k]
        add(peak[k].idxmax(), f"highest imbalance price of {y}, £{peak[k].max():,.0f}")
        add(low[k].idxmin(), f"lowest imbalance price of {y}, −£{-low[k].min():,.0f}" if low[k].min() < 0 else f"lowest imbalance price of {y}")
        add(q.trader.idxmax(), f"trader's best day of {y}"); add(q.maker.idxmin(), f"market maker's worst day of {y}")
        typ = ((q.maker - q.maker.median()).abs() / q.maker.std() + (q.trader - q.trader.median()).abs() / q.trader.std() + (peak[k] - peak[k].median()).abs() / peak[k].std())
        for d in typ.nsmallest(2).index: add(d, f"ordinary day in {y}")
    return dict(sorted(out.items()))


def main():
    WEB.mkdir(parents=True, exist_ok=True)
    dump = lambda n, o: (WEB / n).write_text(json.dumps(o, separators=(",", ":")))
    v = pd.read_parquet(ROOT / "data/views.parquet"); S = list(sessions(v))
    daily = {k: pd.read_csv(ROOT / f"results/daily_{k}.csv", index_col=0) for k in ("backtest", "warmup")}
    dump("backtest.json", block([s for s in S if s[0] < "2024"]))

    # ---- days for the animations, with the fair price split by input group
    days = pick(S, pd.concat(daily.values())); T = [s for s in S if s[0] in days]; w = block(T); w["why"] = [days[s[0]] for s in T]
    d = pd.read_parquet(ROOT / "data/public.parquet"); d["day"] = d.start.dt.tz_convert("Europe/London").dt.date.astype(str)
    m = ReferenceMaker(); parts = []
    for m0, te, past in months(d, FIRST):
        X = te[te.day.isin(days)]
        if len(X): m.fit(past); parts.append(m.model.contributions(X.drop(columns=HIDDEN)).join(X[["start", "lead", *SHOWN]]))
    c = pd.concat(parts).sort_values(["start", "lead"])
    assert len(c) == sum(w["len"]) * LEADS
    total = c.mid_last + c[["base", *GROUPS]].sum(axis=1); fm = np.concatenate([s[4].ravel() for s in T])
    assert np.nanmax(np.abs(total.to_numpy() - fm)) < 0.051
    w["groups"] = list(GROUPS); w["contrib"] = {g: pack(c[g], .1) for g in GROUPS}; w["base"] = pack(c["base"], .1)
    w["inputs"] = {k: pack(c[k], {"wind_fc": .01, "demand_fc": .01, "outage": .01}.get(k, .1)) for k in SHOWN}
    dump("days.json", w)

    # ---- who trades well: result per MWh by counterparty and by the trader's edge at entry (first customer draw)
    M, tr = ReferenceMaker(), ReferenceTrader(); rows = []
    for s in S:
        if s[0] >= "2024": break
        log = []; play_day(*s[1:], M, tr, 1, log=log); rows += [(e[4], e[2], e[3], e[5], e[7], s[2][e[1]]) for e in log]
    t = pd.DataFrame(rows, columns=["who", "lead", "side", "px", "view", "sip"]); t["edge"] = t.side * (t.view - t.px); t["won"] = t.side * (t.sip - t.px)
    q = t[t.who == 1]; b = pd.cut(q.edge, [0, 5, 10, 15, 20, 30, 40, 60, 100, 1000]); cal = q.groupby(b, observed=True).agg(edge=("edge", "mean"), won=("won", "mean"), n=("won", "size"))
    calib = {"edge": cal.edge.round(1).tolist(), "won": cal.won.round(2).tolist(), "n": cal.n.tolist()}
    party = {k: {"per_mwh": round(-float(t[t.who == i].won.mean()), 2), "mwh": int((t.who == i).sum() * 2.5)} for k, i in (("customers", 0), ("trader", 1))}
    lead = {k: (-t[t.who == i].groupby("lead").won.mean()).round(2).reindex(range(1, 13)).tolist() for k, i in (("customers", 0), ("trader", 1))}

    err = {c: {str(y): round(float(e), 2) for y, e in (v.sip - v[c]).abs().groupby(v.start.dt.year).mean().items()} for c in ("public", "maker", "trader")}
    dump("summary.json", {
        "rules": RULES, "maker": ReferenceMaker.PARAMS, "trader": ReferenceTrader.PARAMS, "error": err,
        "score": {k: json.loads((ROOT / f"results/{k}.json").read_text()) for k in daily},
        "daily": {k: {"day": x.index.tolist(), **{c: x[c].round(0).astype(int).tolist() for c in ("maker", "trader", "customers", "spread")}} for k, x in daily.items()},
        "fairness": json.loads((ROOT / "results/fairness.json").read_text()), "calibration": calib, "party": party, "party_lead": lead})
    for f in sorted(WEB.glob("*.json")): print(f.name, round(f.stat().st_size / 1e6, 2), "MB")
    print(days); print(calib, party, lead)


if __name__ == "__main__":
    main()
