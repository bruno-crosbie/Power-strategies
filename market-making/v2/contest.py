"""Plays two entries against each other.   Run from market-making/ with v2/data/state.parquet in place.

  python v2/contest.py forecasts [--maker M] [--trader T]      fit both month by month -> v2/data/match.parquet, match_views.parquet
  python v2/contest.py play [2022-01-01 2024-01-01] [...]      play the period over all customer draws and print the score
  python v2/contest.py results [...]                           both official periods -> v2/results/*.json, daily.csv
  M, T: module:Class, e.g. v2.entries.my_trader.trader:MyTrader. Default: the sealed entries; reference:ReferenceMaker and reference:ReferenceTrader are the reference players.   --seeds 20

`forecasts` is needed again only after fit or predict has changed. Changes to quote, on_trade or act need `play` alone.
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

ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT.parent)]
from book import book  # noqa: E402
from contracts import DATA, build, levels  # noqa: E402
from curve import PLAYERS, Curve  # noqa: E402
from engine2 import RULES, play  # noqa: E402

FIRST = "2021-11-01"; MAKER, TRADER = "v2.entries.compass.maker:CompassMaker", "v2.entries.ensemble.trader:EnsembleTrader"
PERIODS = {"backtest": ("2022-01-01", "2024-01-01"), "warmup": ("2024-01-01", None)}


def load(spec):
    m, c = spec.split(":"); return getattr(importlib.import_module(m), c)()


def predict(p, X):
    """The view of one player. It gets no prices of the days it predicts, and each row must depend on that row alone."""
    X = X.drop(columns=["base", "peak", "settled"]); v = p.predict(X.copy())[["base", "peak"]].to_numpy(float); i = np.random.default_rng(0).permutation(len(X))[:max(1, len(X) // 7)]
    if not np.allclose(p.predict(X.iloc[i].copy())[["base", "peak"]].to_numpy(float), v[i], atol=0.01, equal_nan=True): raise ValueError("predict uses other rows")
    return v.round(2)


def _month(a):
    d, m, players = a; te = d[(d.today >= m) & (d.today < m + pd.offsets.MonthBegin(1))]; past = d[d.day <= m - pd.Timedelta(days=1)]
    out = te[["clock", "today", "hour", "day", "ahead", "base", "peak"]].rename(columns={"base": "base_true", "peak": "peak_true"})
    for n, s in players.items(): p = load(s) if s else Curve(**PLAYERS["public"]); p.fit(past.copy()); v = predict(p, te); out[f"{n}_base"], out[f"{n}_peak"] = v.T
    return out


def views(d, maker=MAKER, trader=TRADER, first=FIRST):
    d = d[~d.settled]; players = {"public": None, "maker": maker, "trader": trader}
    with ProcessPoolExecutor() as ex: return pd.concat(ex.map(_month, [(d, m, players) for m in pd.date_range(first, d.today.max(), freq="MS")]), ignore_index=True)


def _play(a):
    B, maker, trader, seed = a; r = play(B, load(maker), load(trader), seed); return {k: r[k] for k in ("maker", "trader", "customers")} | {"low": r["low"], "trades": r["trades"]}


def score(R, days) -> dict:
    """Money of each side, mean over the customer draws. `sure`: share of block bootstraps (4 weeks) in which the leader stays ahead."""
    M = {k: np.array([r[k] for r in R]) for k in ("maker", "trader", "customers")}; gap = (M["maker"] - M["trader"]).mean(0); n = len(gap); b = min(28, n)
    rng = np.random.default_rng(0); i = (rng.integers(0, n, (4000, -(-n // b)))[:, :, None] + np.arange(b)).reshape(4000, -1)[:, :n] % n; s = gap[i].sum(1); t = {k: v.sum(1) for k, v in M.items()}
    return {"first": days[0], "last": days[-1], **{k: round(v.mean()) for k, v in t.items()}, "leader": "market maker" if gap.sum() > 0 else "trader", "lead": round(abs(gap.sum())), "sure": round(float(((s > 0) == (gap.sum() > 0)).mean()), 3),
            "maker_range": [round(t["maker"].min()), round(t["maker"].max())], "trader_range": [round(t["trader"].min()), round(t["trader"].max())], "lowest_pot": round(min(r["low"] for r in R)), "trades": round(np.mean([r["trades"] for r in R]))}


def match(c, first, last, maker=MAKER, trader=TRADER, seeds=RULES["customer_seeds"], complete=True):
    B = book(c, first, last, [k for k, v in RULES["products"].items() if not v.get("display")], complete)
    with ProcessPoolExecutor() as ex: R = list(ex.map(_play, [(B, maker, trader, k) for k in range(1, seeds + 1)]))
    s = score(R, B["days"]); day = pd.DataFrame({k: np.mean([r[k] for r in R], 0) for k in ("maker", "trader", "customers")}, index=pd.Index(B["days"], name="day"))
    s["by_year"] = {y: {k: round(v) for k, v in x.sum().items()} for y, x in day.groupby(day.index.str[:4])}; return s, day


def main():
    p = argparse.ArgumentParser(); p.add_argument("cmd", choices=["forecasts", "play", "results"]); p.add_argument("range", nargs="*", default=["2022-01-01", "2024-01-01"])
    p.add_argument("--maker", default=MAKER); p.add_argument("--trader", default=TRADER); p.add_argument("--seeds", type=int, default=RULES["customer_seeds"]); a = p.parse_args()
    if a.cmd == "play": print(json.dumps(match(pd.read_parquet(DATA / "match.parquet"), *a.range, a.maker, a.trader, a.seeds)[0], indent=1)); return
    if a.cmd == "results":
        c = pd.read_parquet(DATA / "match.parquet"); (ROOT / "results").mkdir(exist_ok=True); days = []
        for n, (x, y) in PERIODS.items(): s, d = match(c, x, y or str((c.today.max() + pd.Timedelta(days=1)).date()), a.maker, a.trader, a.seeds); days.append(d); (ROOT / f"results/{n}.json").write_text(json.dumps(s, indent=1)); print(n, json.dumps(s))
        pd.concat(days).round(0).astype(int).to_csv(ROOT / "results/daily.csv"); return
    d = pd.read_parquet(DATA / "state.parquet"); v = views(d, a.maker, a.trader); v.to_parquet(DATA / "match_views.parquet"); c = build(v, levels(d)); c.to_parquet(DATA / "match.parquet"); o = c[c.open & c.settle.notna() & (c.today >= "2022-01-01") & (c.today < "2024-01-01") & ~c["prod"].isin(["W2B", "M1B"])]
    print("Mean absolute error 2022-23, £/MWh"); print(pd.DataFrame({n: (o.settle - o[n]).abs().groupby(o["prod"]).mean() for n in ("public", "maker", "trader")}).round(2).to_string())


if __name__ == "__main__": main()
