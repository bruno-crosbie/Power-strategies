"""Contract table -> flat arrays for the referee (engine2.py and docs/terminal/js/engine.js)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent


def book(c: pd.DataFrame, first: str, last: str, products=None, complete=True) -> dict:
    """Contracts first quoted on or after `first` and, if `complete`, settled before `last` (UK dates)."""
    c = c[c["prod"].isin(products)] if products else c
    g = c.groupby(["prod", "start"]); a, b = g.today.transform("min"), g.today.transform("max"); done = c.settle.notna().groupby([c["prod"], c.start]).transform("all"); c = c[(a >= first) & (c.today < last) & (((b < last) & done) | (not complete))].copy()
    days = pd.date_range(first, pd.Timestamp(last) - pd.Timedelta(days=1)); key = c["prod"] + c.start.dt.strftime("%Y%m%d"); code, u = pd.factorize(key); h = c.drop_duplicates(["prod", "start"])
    left = c.assign(o=c.open.astype(int)).iloc[::-1].groupby(code[::-1]).o.cumsum().iloc[::-1]
    f = lambda x: x.to_numpy(float)
    return {"days": [str(x.date()) for x in days], "prod": h["prod"].tolist(), "start": h.start.dt.strftime("%Y-%m-%d").tolist(), "end": h.end.dt.strftime("%Y-%m-%d").tolist(), "hours": f(h.hours), "settle": f(h.settle.round(2)),
            "clock": ((c.today - days[0]).dt.days * 11 + c.hour - 7).to_numpy(), "c": code, "open": c.open.to_numpy(), "final": c.final.to_numpy(), "left": left.to_numpy(),
            **{k: np.round(f(c[k]), 2) for k in ("maker", "trader", "public", "unc")},
            **{a: f(c[b]) for a, b in (("sdm", "sd_maker"), ("sdt", "sd_trader"), ("sdp", "sd_public"))}, "k0": f(h.k0), "kstep": f(h.kstep)}
