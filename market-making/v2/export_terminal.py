"""Data files of the terminal page docs/terminal/, from contest.py forecasts and results.   python v2/export_terminal.py REMIT_FILE"""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from book import book
from contracts import NAMES
from engine2 import RULES
from contest import MAKER, PERIODS, TRADER, load

ROOT = Path(__file__).resolve().parent; DATA, WEB = ROOT / "data", ROOT.parents[1] / "docs/terminal/data"
REMIT = ["mrid", "revisionNumber", "publishTime", "affectedUnit", "unavailabilityType", "eventType", "fuelType", "normalCapacity", "availableCapacity", "eventStartTime", "eventEndTime", "eventStatus"]
FIRST, SHOWN = "2022-01-01", ["DAB", "DAP", "WEB", "W1B", "W1P", "W2B", "M1B"]


def pack(a, scale=1.0, dtype="<i4"):
    a = np.asarray(a, float); lo = np.iinfo(dtype).min; q = np.where(np.isfinite(a), np.rint(np.nan_to_num(a) / scale), lo).astype(dtype)
    return {"scale": scale, "type": dtype[1:], "data": base64.b64encode(q.tobytes()).decode()}


def unpack(p):
    a = np.frombuffer(base64.b64decode(p["data"]), "<" + p["type"]); return np.where(a == np.iinfo(a.dtype).min, np.nan, np.round(a * p["scale"], 2))


def outages(r, first, day=None):
    """Unplanned outages of at least 200 MW, at the time each was first published; `day`: that UK day only."""
    if not len(r): return {k: [] for k in ("t", "unit", "fuel", "mw", "h")}
    r = r[(r.unavailabilityType == "Unplanned") & (r.eventType == "Production unavailability") & (r.eventStatus != "Dismissed")].sort_values(["mrid", "revisionNumber"]).drop_duplicates("mrid").copy()
    if day is not None: r = r[r.revisionNumber == 1]
    for c in ("publishTime", "eventStartTime", "eventEndTime"): r[c] = pd.to_datetime(r[c], utc=True, format="ISO8601") if r[c].dtype == object or str(r[c].dtype).startswith("str") else r[c]
    r["mw"] = r.normalCapacity - r.availableCapacity; r = r[(r.mw >= 200) & (r.publishTime >= pd.Timestamp(first, tz="UTC"))].sort_values("publishTime")
    loc = r.publishTime.dt.tz_convert("Europe/London").dt.tz_localize(None); h = ((r.eventEndTime - r.publishTime).dt.total_seconds() / 3600).round().clip(0, 9999).fillna(0)
    if day is not None: k = loc.dt.normalize() == day; r, loc, h = r[k], loc[k], h[k]
    t = (loc - pd.Timestamp(first)).dt.total_seconds() // 60
    return {"t": t.astype(int).tolist(), "unit": r.affectedUnit.fillna("unit").str.slice(0, 14).tolist(), "fuel": r.fuelType.fillna("").tolist(), "mw": r.mw.round().astype(int).tolist(), "h": h.astype(int).tolist()}


def main():
    WEB.mkdir(parents=True, exist_ok=True); c = pd.read_parquet(DATA / "match.parquet"); c = c[c.today <= (sys.argv[2] if len(sys.argv) > 2 else "2100")]; last = c.today.max() + pd.Timedelta(days=1)
    B = book(c, FIRST, str(last.date()), SHOWN, complete=False); out = {k: B[k] for k in ("prod", "start", "end")}; out["first"] = FIRST; out["days"] = len(B["days"])
    out |= {"hours": B["hours"].astype(int).tolist(), "settle": pack(B["settle"], .01), "clock": pack(B["clock"]), "c": pack(B["c"], 1, "<i2"), "left": pack(B["left"], 1, "<i2"), "flag": pack(B["open"] + 2 * B["final"], 1, "<i2")}
    out |= {k: pack(B[k], .01) for k in ("maker", "trader", "public", "unc", "sdm", "sdt", "sdp")}
    out |= {k: [None if x != x else x for x in B[k].tolist()] for k in ("k0", "kstep")}
    out |= {"rules": RULES, "names": {k: NAMES[k] for k in SHOWN}, "makerP": load(MAKER).PARAMS, "traderP": load(TRADER).PARAMS}
    (WEB / "book.json").write_text(json.dumps(out, separators=(",", ":")))
    v = pd.read_parquet(DATA / "match_views.parquet"); v = v[(v.today >= FIRST) & (v.today < last) & v.hour.isin([8, 13]) & (v.ahead <= 14)]; day = (v.today - pd.Timestamp(FIRST)).dt.days * 2 + (v.hour == 13)
    m = np.full((len(B["days"]) * 2, 14, 2), np.nan)
    for i, k in enumerate(("maker_base", "maker_peak")): m[day, v.ahead - 1, i] = v[k]
    t = pd.read_parquet(DATA / "state.parquet", columns=["day", "base", "peak"]).drop_duplicates("day").set_index("day"); t = t.reindex(pd.date_range(FIRST, periods=len(B["days"]) + 20))
    (WEB / "curve.json").write_text(json.dumps({"curve": pack(m.ravel(), .1, "<i2"), "base": pack(t.base, .01), "peak": pack(t.peak, .01)}, separators=(",", ":")))
    (WEB / "news.json").write_text(json.dumps(outages(pd.read_parquet(sys.argv[1], columns=REMIT), FIRST), separators=(",", ":")))
    r = pd.read_csv(ROOT / "results/daily.csv", index_col=0); (WEB / "contest.json").write_text(json.dumps({"first": r.index[0], "cut": PERIODS["warmup"][0], "maker": pack(r.maker), "trader": pack(r.trader),
        **{n: json.loads((ROOT / f"results/{n}.json").read_text()) for n in PERIODS}}, separators=(",", ":")))
    for f in sorted(WEB.glob("*.json")): print(f.name, round(f.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__": main()
