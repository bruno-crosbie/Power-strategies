"""Plays every finished delivery day that has not been played yet. Runs each evening (.github/workflows/market-making.yml).

Each day is played once, with the player versions listed in entries.json for that day, on data as published, and is never
recomputed. Monthly models are refitted on rows before the month, so a later run gives the same model.

  live/history.parquet   market state from Nov 2024 to 22 Dec 2026 (training rows for the live months; the trader uses two years)
  live/remit.parquet     outage messages that can still affect a later day
  live/days/*.parquet    one file per day played: market state and both price views
  live/ledger.csv        result per day, mean over all customer draws

  python live.py                      normal run
  python live.py init DATA_DIR        build history.parquet and remit.parquet from data/ (done once)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from dataset import FEATURES, build, merge, raw_api, raw_files
from forecasts import add_public, view
from run import load, play, score

ROOT = Path(__file__).resolve().parent
LIVE, WEB = ROOT / "live", ROOT.parent / "docs/market-making/data/live.json"
HIST, REMIT, LEDGER, DAYS = LIVE / "history.parquet", LIVE / "remit.parquet", LIVE / "ledger.csv", LIVE / "days"
STATE = ["start", *[f for f in FEATURES], "sip", "mid"]
UTC = "datetime64[ns, UTC]"


def slim(d):
    d = d.copy()
    for c in d.columns:
        if c not in ("start", "lead", "clock"): d[c] = d[c].astype("float32").round(3)
    return d


def init(folder):
    LIVE.mkdir(exist_ok=True); d = pd.read_parquet(ROOT / "data/state.parquet"); end = d.start.max() + pd.Timedelta(minutes=30)
    slim(d[d.start >= pd.Timestamp("2024-11-01", tz="UTC")][STATE]).to_parquet(HIST, compression="zstd", compression_level=19)
    raw = merge(raw_files(Path(folder)), raw_api(end - pd.Timedelta(days=11), end)); keep_open(raw["remit"], end); print("history to", end)


def keep_open(r, t):
    """All revisions of messages that end after t - 2 days in any revision."""
    r = r[r.mrid.isin(r[r.b >= t - pd.Timedelta(days=2)].mrid.unique())]; r.to_parquet(REMIT, compression="zstd")


def version(entries, side, day):
    return [e for e in entries[side] if e["from"] <= day][-1]


def publish(entries):
    led = pd.read_csv(LEDGER) if LEDGER.exists() else pd.DataFrame(); s0 = entries.get("season_start")
    out = {"updated": pd.Timestamp.now(tz="Europe/London").strftime("%-d %b %Y, %H:%M"), "entries": all(e[-1]["sealed"] for e in (entries["maker"], entries["trader"])),
           "season": bool(s0 and len(led) and led.day.max() >= s0), "players": {k: entries[k][-1]["name"] for k in ("maker", "trader")}}
    if len(led):
        if out["season"]: led = led[led.day >= s0]
        out["daily"] = {"day": led.day.tolist(), **{c: led[c].round(0).astype(int).tolist() for c in ("maker", "trader", "customers")}}
        out["score"] = score(led.assign(seed=0, clipped=0))
        if out["score"]["days"] < 14: out["score"]["lead_sure"] = None                 # too few days to judge
    WEB.write_text(json.dumps(out, separators=(",", ":")))


def main():
    now = pd.Timestamp.now(tz="UTC"); entries = json.loads((ROOT / "entries.json").read_text())
    DAYS.mkdir(parents=True, exist_ok=True)
    old = pd.concat([pd.read_parquet(HIST), *[pd.read_parquet(f)[STATE] for f in sorted(DAYS.glob("*.parquet"))]], ignore_index=True); old["start"] = old.start.astype(UTC)
    first = old.start.max() + pd.Timedelta(minutes=30); end = now.tz_convert("Europe/London").normalize().tz_convert("UTC")       # today, UK time, is not finished
    if first >= end: print("nothing to play"); publish(entries); return
    raw = raw_api(first - pd.Timedelta(days=11), min(now, end + pd.Timedelta(days=1)))
    raw = merge({**raw, "remit": pd.read_parquet(REMIT)}, raw)
    new = build(raw, start=first, end=end)[STATE]; new["day"] = new.start.dt.tz_convert("Europe/London").dt.date.astype(str)
    ledger = pd.read_csv(LEDGER) if LEDGER.exists() else pd.DataFrame(); played = None
    for day, rows in new.groupby("day"):
        n = len(rows) // 12; have = rows[rows.lead == 1].sip.notna().sum()
        if have < n - 1: print(day, f"has {have} of {n} imbalance prices, waiting"); break
        rows = slim(rows.drop(columns="day")); old = pd.concat([old, rows], ignore_index=True); m0 = rows.start.min().normalize().replace(day=1)
        d = old.assign(clock=old.start - old.lead * pd.Timedelta(minutes=30)).sort_values(["start", "lead"], ascending=[True, False]).reset_index(drop=True)
        d = add_public(d, m0 - pd.Timedelta(days=370)); k = d.start >= rows.start.min(); v = d[k][[*STATE, "public", "unc"]].copy(); use = {}       # public forecast also for training rows: the market maker uses it
        for side in ("maker", "trader"):
            use[side] = version(entries, side, day); v[side] = view(load(use[side]["spec"]), d, m0)[k]
        r = play(v[["start", "lead", "sip", "public", "unc", "maker", "trader"]], use["maker"]["spec"], use["trader"]["spec"]); a = r[["maker", "trader", "customers", "spread", "trades"]].mean()
        v.to_parquet(DAYS / f"{day}.parquet", compression="zstd", compression_level=19)
        ledger = pd.concat([ledger, pd.DataFrame([{"day": day, **a.round(2), "maker_version": use["maker"]["name"], "trader_version": use["trader"]["name"], "played_at": now.strftime("%Y-%m-%dT%H:%MZ")}])], ignore_index=True)
        ledger.to_csv(LEDGER, index=False); played = rows.start.max(); print(day, a.round(0).to_dict())
    if played is not None: keep_open(raw["remit"], played)
    publish(entries)


if __name__ == "__main__":
    init(sys.argv[2]) if sys.argv[1:2] == ["init"] else main()
