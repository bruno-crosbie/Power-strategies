"""Market state of every GB half-hour as it was known at each of 12 quoting times.

A delivery half-hour ("slot") starting at s is quoted at s - 6 h, s - 5.5 h, ... s - 30 min. One row is written per
slot and lead L (L half-hours before delivery; the clock is T = s - 30 min x L).

Timing rules (same as rolling/build_dataset.py and imbalance/features.py)
  outturn of a period (SIP, NIV, MID) is public 30 min after it ends, so at T the latest known period is L + 2 before s
  wind (WINDFOR) and demand (NDF) forecasts: latest vintage with publish time <= T
  outages (REMIT): latest revision of each message with publish time <= T

Sources: Elexon Insights API. History comes from the files of remit/src/pull_*.py; `raw_api` downloads recent days.
Run: python dataset.py DATA_DIR [END_DATE]   -> data/state.parquet
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
OUT = ROOT / "data"
LEADS = 12
HH = pd.Timedelta(minutes=30)
START = pd.Timestamp("2021-07-01", tz="UTC")       # NDF vintages are complete from late June 2021

FEATURES = {
    "mid_last": "Within-day price, last published (£/MWh)",
    "mid_mean24": "Within-day price, 24 h mean (£/MWh)",
    "mid_d1": "Within-day price, same half-hour one day earlier (£/MWh)",
    "mid_d7": "Within-day price, same half-hour one week earlier (£/MWh)",
    "sip_last": "Imbalance price, last published (£/MWh)",
    "spread_2h": "Imbalance minus within-day price, 2 h mean (£/MWh)",
    "spread_24h": "Imbalance minus within-day price, 24 h mean (£/MWh)",
    "niv_last": "System imbalance volume, last published (MWh)",
    "niv_2h": "System imbalance volume, 2 h mean (MWh)",
    "niv_24h": "System imbalance volume, 24 h mean (MWh)",
    "wind_fc": "Wind forecast (GW)",
    "wind_rev": "Wind forecast change over the last 6 h (GW)",
    "wind_ramp": "Wind forecast minus forecast for the last published half-hour (GW)",
    "demand_fc": "Demand forecast (GW)",
    "demand_ramp": "Demand forecast minus forecast for the last published half-hour (GW)",
    "outage": "Unplanned outages in force at delivery (GW)",
    "outage_new": "Unplanned outages first announced in the last 12 h (GW)",
    "sp_sin": "Time of day (sine)",
    "sp_cos": "Time of day (cosine)",
    "weekend": "Weekend (1/0)",
    "lead": "Half-hours before delivery",
}


def _imb():
    sys.path.append(str(REPO / "imbalance"))
    spec = importlib.util.spec_from_file_location("imb_data", REPO / "imbalance" / "data.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


# ------------------------------------------------------------------ raw data
def _norm_remit(r: pd.DataFrame) -> pd.DataFrame:
    r = r[(r.unavailabilityType == "Unplanned") & (r.eventType == "Production unavailability")].copy()
    for c in ("publishTime", "eventStartTime", "eventEndTime"):
        r[c] = pd.to_datetime(r[c], utc=True, errors="coerce", format="ISO8601" if r[c].dtype == object or str(r[c].dtype) == "str" else None)
    r["mw"] = (r.normalCapacity.astype(float) - r.availableCapacity.astype(float)).clip(lower=0)
    r.loc[r.eventStatus == "Dismissed", "mw"] = 0.0
    r = r.rename(columns={"publishTime": "publish", "eventStartTime": "a", "eventEndTime": "b", "revisionNumber": "rev"})
    return r[["mrid", "rev", "publish", "a", "b", "mw"]].dropna().drop_duplicates(["mrid", "rev"], keep="last")


def raw_files(folder: Path) -> dict:
    sp = pd.read_parquet(folder / "prices/system_prices.parquet")
    md = pd.read_parquet(folder / "prices/mid_apx.parquet"); md = md[(md.dataProvider == "APXMIDP") & (md.volume > 0)]
    wf = pd.read_parquet(folder / "forecasts/windfor.parquet"); nd = pd.read_parquet(folder / "forecasts/ndf.parquet")
    t = lambda s: pd.to_datetime(s, utc=True)
    wf = pd.DataFrame({"publish": t(wf.publishTime), "target": t(wf.startTime), "value": wf.generation / 1000.0})
    nd = pd.DataFrame({"publish": t(nd.publishTime), "target": t(nd.startTime), "value": nd.demand / 1000.0})
    lead = nd.target - nd.publish
    return {"sp": pd.DataFrame({"start": t(sp.startTime), "sip": sp.systemSellPrice.astype(float), "niv": sp.netImbalanceVolume.astype(float)}),
            "mid": pd.DataFrame({"start": t(md.startTime), "mid": md.price.astype(float)}),
            "wind": wf, "demand": nd[(lead >= pd.Timedelta(0)) & (lead <= pd.Timedelta(hours=16))],
            "remit": _norm_remit(pd.read_parquet(folder / "remit_all_revisions.parquet"))}


def raw_api(a: pd.Timestamp, b: pd.Timestamp) -> dict:
    """Download [a, b) from the public API (no key)."""
    m = _imb(); S = m.SOURCES
    days = [d.date() for d in pd.date_range(a.floor("D"), b.floor("D"), freq="D")]
    pull = lambda d: m.get("datasets/REMIT", {"publishDateTimeFrom": f"{d}T00:00Z", "publishDateTimeTo": f"{d + dt.timedelta(days=1)}T00:00Z"})
    with ThreadPoolExecutor(4) as ex:
        rem = pd.DataFrame([x for rows in ex.map(pull, days) for x in rows])
    lead16 = m._vintages("NDF", "demand", a, b, 16, {"boundary": "N"})
    g = lambda d: d.assign(value=d.value / 1000.0)
    return {"sp": S["system_prices"](a, b)[["start", "sip", "niv"]], "mid": S["mid"](a, b)[["start", "mid"]],
            "wind": g(S["windfor"](a, b)), "demand": g(lead16), "remit": _norm_remit(rem)}


def merge(*parts: dict) -> dict:
    keys = {"sp": ["start"], "mid": ["start"], "wind": ["publish", "target"], "demand": ["publish", "target"], "remit": ["mrid", "rev"]}
    out = {}
    for k, key in keys.items():
        fr = [p[k].copy() for p in parts]
        for f in fr:
            for c in f.columns:
                if isinstance(f[c].dtype, pd.DatetimeTZDtype): f[c] = f[c].astype("datetime64[ns, UTC]")
        out[k] = pd.concat(fr, ignore_index=True).drop_duplicates(key, keep="last").reset_index(drop=True)
    return out


# ------------------------------------------------------------------ as-known lookups
def _asof(v: pd.DataFrame, target, cutoff) -> np.ndarray:
    """Latest vintage of `target` published at or before `cutoff`."""
    q = pd.DataFrame({"target": target, "publish": cutoff, "i": np.arange(len(target))}).sort_values("publish")
    return pd.merge_asof(q, v.sort_values("publish"), on="publish", by="target").sort_values("i")["value"].to_numpy()


def _outages(r: pd.DataFrame, t0: pd.Timestamp, n: int, L: int):
    """MW of outage covering each slot, from revisions that were the latest public ones at s - 30 min x L."""
    r = r.sort_values(["mrid", "publish", "rev"])
    nxt = r.groupby("mrid").publish.shift(-1); first = r.groupby("mrid").publish.transform("first")
    ix = lambda t: np.ceil((t - t0) / HH).to_numpy()                # first slot whose start is at or after t
    lo = np.maximum(ix(r.a), ix(r.publish) + L)
    hi = np.minimum(ix(r.b), np.where(nxt.isna(), n, ix(nxt.fillna(t0)) + L))
    hi_new = np.minimum(hi, ix(first + pd.Timedelta(hours=12)) + L)
    def acc(lo, hi):
        lo = np.clip(lo, 0, n).astype(int); hi = np.clip(hi, 0, n).astype(int); k = hi > lo
        d = np.zeros(n + 1); np.add.at(d, lo[k], r.mw.to_numpy()[k]); np.add.at(d, hi[k], -r.mw.to_numpy()[k])
        return np.cumsum(d)[:n] / 1000
    return acc(lo, hi), acc(lo, hi_new)


def build(raw: dict, start=START, end=None) -> pd.DataFrame:
    """Rows for slots in [start, end). `end` may lie in the future: outcomes are then missing."""
    raw = merge(raw)                                # one time resolution, no duplicates
    end = end if end is not None else raw["sp"].start.max().floor("D")
    t0 = start - pd.Timedelta(days=10)
    df = pd.DataFrame({"start": pd.date_range(t0, end, freq="30min", inclusive="left").astype("datetime64[ns, UTC]")})
    df = df.merge(raw["sp"], on="start", how="left").merge(raw["mid"], on="start", how="left")
    spread = (df.sip - df.mid).where(lambda s: s.abs() >= 1e-6, 0.0).where(df.sip.notna() & df.mid.notna())
    mid = df.mid.ffill(limit=4)
    loc = df.start.dt.tz_convert("Europe/London"); sp = loc.dt.hour * 2 + loc.dt.minute // 30
    hour = df.start.dt.floor("h"); n = len(df); out = []
    for L in range(LEADS, 0, -1):
        k = L + 2; T = df.start - L * HH; known = df.start - k * HH
        roll = lambda s, w: s.shift(k).rolling(w, min_periods=max(1, w // 2)).mean()
        wind = _asof(raw["wind"], hour, T); dem = _asof(raw["demand"], df.start, T)
        o, on = _outages(raw["remit"], t0, n, L)
        out.append(pd.DataFrame({
            "start": df.start, "lead": L, "sip": df.sip, "mid": df.mid,
            "mid_last": mid.shift(k), "mid_mean24": roll(mid, 48), "mid_d1": mid.shift(48), "mid_d7": mid.shift(336),
            "sip_last": df.sip.shift(k), "spread_2h": roll(spread, 4), "spread_24h": roll(spread, 48),
            "niv_last": df.niv.shift(k), "niv_2h": roll(df.niv, 4), "niv_24h": roll(df.niv, 48),
            "wind_fc": wind, "wind_rev": wind - _asof(raw["wind"], hour, T - pd.Timedelta(hours=6)),
            "wind_ramp": wind - _asof(raw["wind"], known.dt.floor("h"), T),
            "demand_fc": dem, "demand_ramp": dem - _asof(raw["demand"], known, known),
            "outage": o, "outage_new": on,
            "sp_sin": np.sin(2 * np.pi * sp / 48), "sp_cos": np.cos(2 * np.pi * sp / 48), "weekend": (loc.dt.dayofweek >= 5).astype(float),
        }))
    d = pd.concat(out, ignore_index=True)
    d = d[d.start >= start].sort_values(["start", "lead"], ascending=[True, False]).reset_index(drop=True)
    d.insert(0, "clock", d.start - d.lead * HH)
    return d


if __name__ == "__main__":
    folder = Path(sys.argv[1]); OUT.mkdir(exist_ok=True)
    raw = raw_files(folder)
    end = pd.Timestamp(sys.argv[2], tz="UTC") if len(sys.argv) > 2 else None
    if end is not None and end > raw["sp"].start.max():
        raw = merge(raw, raw_api(raw["sp"].start.max().floor("D") - pd.Timedelta(days=2), end))
    d = build(raw, end=end)
    d.to_parquet(OUT / "state.parquet")
    print(d.shape, d.start.min(), d.start.max())
    print(d.isna().groupby(d.start.dt.year).mean().T.round(4).loc[lambda x: x.max(axis=1) > 0].to_string())
    print(d.describe().T[["mean", "std", "min", "max"]].drop(["start", "clock"], errors="ignore").to_string())
