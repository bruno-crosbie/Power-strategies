"""Backtest and warm-up replay.

  python run.py forecasts                     fit both players month by month -> data/views.parquet
  python run.py reference                     the same for the two reference players -> data/views_reference.parquet (fairness.py)
  python run.py play [2022-01-01 2024-01-01]  play a period over all customer draws and print the score
  python run.py all                           both official periods -> results/*.json, results/daily_*.csv
  options: --maker module:Class  --trader module:Class  --seeds 20
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from engine import LEADS, RULES, play_day  # noqa: E402
from forecasts import EPOCH, add_public, view  # noqa: E402

FIRST = pd.Timestamp("2022-01-01", tz="UTC")
PERIODS = {"backtest": ("2022-01-01", "2024-01-01"), "warmup": ("2024-01-01", None)}
MAKER, TRADER = "entries.consensus.maker:ConsensusMaker", "entries.challenger.trader:Challenger"


def load(spec):
    m, c = spec.split(":"); return getattr(importlib.import_module(m), c)()


def _view(spec, first):
    d = pd.read_parquet(ROOT / "data/public.parquet"); return view(load(spec), d, first)


REFERENCE = "maker.quoting:ReferenceMaker", "trader.reference:ReferenceTrader"


def forecasts(maker=MAKER, trader=TRADER, out="views"):
    d = add_public(pd.read_parquet(ROOT / "data/state.parquet"), FIRST); d.to_parquet(ROOT / "data/public.parquet")
    with ProcessPoolExecutor(2) as ex: fm, ft = ex.map(_view, (maker, trader), (FIRST, FIRST))
    v = d[["start", "lead", "sip", "public", "unc"]].assign(maker=fm, trader=ft)[d.start >= FIRST]
    v.to_parquet(ROOT / f"data/{out}.parquet"); return v


def sessions(v: pd.DataFrame):
    """Arrays per delivery day (UK): slot number since 1 Jul 2021, prices and views with one column per lead."""
    v = v.sort_values(["start", "lead"]); st = v.start.to_numpy()[::LEADS]; st = pd.DatetimeIndex(st).tz_localize("UTC") if pd.DatetimeIndex(st).tz is None else pd.DatetimeIndex(st)
    day = st.tz_convert("Europe/London").date; g = lambda c: v[c].to_numpy(float).reshape(-1, LEADS)
    A = {c: g(c) for c in ("maker", "trader", "public")}; sip = np.round(g("sip")[:, 0], 2); unc = g("unc")[:, 0]
    cut = np.r_[0, np.flatnonzero(day[1:] != day[:-1]) + 1, len(st)]
    for a, b in zip(cut[:-1], cut[1:]):
        yield str(day[a]), int((st[a] - EPOCH) / pd.Timedelta(minutes=30)), sip[a:b], unc[a:b], A["maker"][a:b], A["trader"][a:b], A["public"][a:b]


def _season(a):
    S, mk, tr, seed, rules = a; M, T = load(mk), load(tr)
    out = []
    for name, slot0, sip, unc, fm, ft, ref in S:
        r = play_day(slot0, sip, unc, fm, ft, ref, M, T, seed, rules)
        out.append((name, r["maker"], r["trader"], r["customers"], r["spread"], r["trades"], r["clipped"]))
    return pd.DataFrame(out, columns=["day", "maker", "trader", "customers", "spread", "trades", "clipped"]).assign(seed=seed)


def play(v, maker=MAKER, trader=TRADER, seeds=RULES["customer_seeds"], rules=RULES) -> pd.DataFrame:
    S = list(sessions(v))
    with ProcessPoolExecutor() as ex:
        return pd.concat(ex.map(_season, [(S, maker, trader, k, rules) for k in range(1, seeds + 1)]), ignore_index=True)


def score(r: pd.DataFrame) -> dict:
    d = r.groupby("day")[["maker", "trader", "customers", "spread", "trades"]].mean(); gap = d.maker - d.trader; n = len(d)
    by = r.groupby("seed")[["maker", "trader"]].sum()
    dd = lambda x: float((x.cumsum() - x.cumsum().cummax().clip(lower=0)).min())
    # chance that the lead is more than luck: 7-day block bootstrap of the daily gap
    rng = np.random.default_rng(0); B = min(7, n); k = int(np.ceil(n / B)); x = np.r_[gap, gap[:B]]
    ix = (rng.integers(0, n, (4000, k))[:, :, None] + np.arange(B)).reshape(4000, -1)[:, :n]; tot = x[ix].sum(1)
    lead = "market maker" if gap.sum() > 0 else "trader"
    return {"days": n, "first": d.index[0], "last": d.index[-1], "maker": round(d.maker.sum()), "trader": round(d.trader.sum()),
            "customers": round(d.customers.sum()), "from_spread": round(d.spread.sum()), "trades_per_day": round(d.trades.mean(), 1),
            "leader": lead, "lead": round(abs(gap.sum())), "lead_sure": round(float(((tot > 0) == (gap.sum() > 0)).mean()), 3),
            "maker_range": [round(by.maker.min()), round(by.maker.max())], "trader_range": [round(by.trader.min()), round(by.trader.max())],
            "maker_drawdown": round(dd(d.maker)), "trader_drawdown": round(dd(d.trader)),
            "maker_days_up": round(float((d.maker > 0).mean()), 3), "trader_days_up": round(float((d.trader > 0).mean()), 3),
            "clipped": int(r.clipped.sum())}


def main():
    p = argparse.ArgumentParser(); p.add_argument("cmd"); p.add_argument("range", nargs="*")
    p.add_argument("--maker", default=MAKER); p.add_argument("--trader", default=TRADER); p.add_argument("--seeds", type=int, default=RULES["customer_seeds"])
    a = p.parse_args()
    if a.cmd == "forecasts": v = forecasts(a.maker, a.trader); print(v.describe().to_string()); return
    if a.cmd == "reference": forecasts(*REFERENCE, out="views_reference"); return
    v = pd.read_parquet(ROOT / "data/views.parquet")
    if a.cmd == "play":
        lo, hi = (a.range + ["2022-01-01", "2024-01-01"])[:2] if len(a.range) != 1 else (a.range[0], "2100-01-01")
        if len(a.range) >= 2: lo, hi = a.range[:2]
        v = v[(v.start >= pd.Timestamp(lo, tz="UTC")) & (v.start < pd.Timestamp(hi, tz="UTC"))]
        print(json.dumps(score(play(v, a.maker, a.trader, a.seeds)), indent=1)); return
    (ROOT / "results").mkdir(exist_ok=True)
    for name, (lo, hi) in PERIODS.items():
        w = v[(v.start >= pd.Timestamp(lo, tz="UTC")) & (v.start < pd.Timestamp(hi or "2100-01-01", tz="UTC"))]
        r = play(w, a.maker, a.trader, a.seeds); s = score(r)
        r.groupby("day")[["maker", "trader", "customers", "spread", "trades"]].mean().round(2).to_csv(ROOT / f"results/daily_{name}.csv")
        (ROOT / f"results/{name}.json").write_text(json.dumps(s, indent=1)); print(name, json.dumps(s))


if __name__ == "__main__":
    main()
