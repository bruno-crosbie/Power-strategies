"""Build the half-hourly dataset for the rolling ML study (2021-05 to latest).

Trade: take a position in the GB imbalance spread, SIP - MID, 90 minutes before each half-hour.
A long position is bought at MID and settled at the imbalance price (SIP), so it earns SIP - MID per MWh.

Inputs (Elexon Insights API, pulled by remit/src/pull_prices.py and pull_forecasts.py):
  prices/system_prices.parquet   SIP (systemSellPrice) and NIV per half-hour
  prices/mid_apx.parquet         APX market index price (MID) and volume per half-hour
  forecasts/windfor.parquet      every WINDFOR wind forecast vintage with publish time
  forecasts/ndf.parquet          every NDF demand forecast vintage with publish time

Timing rules (identical to imbalance/features.py):
  decision time T = period start - 90 min
  outturn of a period (SIP, NIV, MID) is public 30 min after it ends, so the latest known period at T is
  5 periods before the target; forecasts use the latest vintage published at or before T.

Run: python rolling/build_dataset.py [DATA_DIR]   -> rolling/data/dataset.parquet
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "remit" / "data"
OUT = ROOT / "data"
OUT.mkdir(exist_ok=True)
START = pd.Timestamp("2021-07-01", tz="UTC")   # NDF vintages are complete from late Jun 2021
LEAD = pd.Timedelta(minutes=90)
K = 5                                           # known-lag in periods

FEATURES = [
    # id, label, unit
    ("niv_last", "NIV, last known period", "MWh"),
    ("niv_mean_2h", "NIV, mean of last 2 h", "MWh"),
    ("niv_mean_24h", "NIV, mean of last 24 h", "MWh"),
    ("spread_last", "SIP - MID, last known period", "£/MWh"),
    ("spread_mean_2h", "SIP - MID, mean of last 2 h", "£/MWh"),
    ("spread_mean_24h", "SIP - MID, mean of last 24 h", "£/MWh"),
    ("shape_28d", "SIP - MID, 28-day median for this half-hour", "£/MWh"),
    ("wind_fc", "Wind forecast for the period", "GW"),
    ("wind_rev", "Wind forecast change since day-ahead", "GW"),
    ("demand_fc", "Demand forecast for the period", "GW"),
    ("mid_mom", "MID, last known minus 24 h mean", "£/MWh"),
    ("sp_sin", "Time of day (sine)", ""),
    ("sp_cos", "Time of day (cosine)", ""),
]


def _asof(vint: pd.DataFrame, targets: pd.Series, cutoff: pd.Series) -> np.ndarray:
    q = pd.DataFrame({"target": targets.reset_index(drop=True), "cutoff": cutoff.reset_index(drop=True), "i": np.arange(len(targets))}).sort_values("cutoff")
    v = vint.rename(columns={"publish": "cutoff"}).sort_values("cutoff")
    out = pd.merge_asof(q, v, on="cutoff", by="target", direction="backward")
    return out.sort_values("i")["value"].to_numpy()


def load():
    sp = pd.read_parquet(DATA / "prices/system_prices.parquet")
    sp = pd.DataFrame({"start": pd.to_datetime(sp.startTime, utc=True), "sip": sp.systemSellPrice.astype(float),
                       "niv": sp.netImbalanceVolume.astype(float)}).drop_duplicates("start", keep="last")
    md = pd.read_parquet(DATA / "prices/mid_apx.parquet")
    md = md[(md.dataProvider == "APXMIDP") & (md.volume > 0)]
    md = pd.DataFrame({"start": pd.to_datetime(md.startTime, utc=True), "mid": md.price.astype(float)}).drop_duplicates("start", keep="last")
    wf = pd.read_parquet(DATA / "forecasts/windfor.parquet")
    wf = pd.DataFrame({"publish": pd.to_datetime(wf.publishTime, utc=True), "target": pd.to_datetime(wf.startTime, utc=True),
                       "value": wf.generation.astype(float) / 1000}).drop_duplicates(["publish", "target"], keep="last")
    nd = pd.read_parquet(DATA / "forecasts/ndf.parquet")
    nd = pd.DataFrame({"publish": pd.to_datetime(nd.publishTime, utc=True), "target": pd.to_datetime(nd.startTime, utc=True),
                       "value": nd.demand.astype(float) / 1000}).drop_duplicates(["publish", "target"], keep="last")
    return sp, md, wf, nd


def build(frames=None, start=START, end=None) -> pd.DataFrame:
    """frames = (sp, md, wf, nd) in the normalised form of load(); default reads the parquet files."""
    sp, md, wf, nd = frames if frames is not None else load()
    end = end if end is not None else sp.start.max().floor("D")   # last complete UTC day of imbalance prices
    grid = pd.DataFrame({"start": pd.date_range(start - pd.Timedelta(days=40), end, freq="30min", inclusive="left")})
    df = grid.merge(sp, on="start", how="left").merge(md, on="start", how="left")
    df["spread"] = df.sip - df.mid
    df.loc[df.spread.abs() < 1e-6, "spread"] = 0.0        # SIP == MID exactly: remove float noise

    T = df.start - LEAD
    df["wind_fc"] = _asof(wf, df.start.dt.floor("h"), T)
    da_cut = df.start.dt.tz_convert("Europe/London").dt.normalize().dt.tz_convert("UTC") - pd.Timedelta(hours=14)
    df["wind_rev"] = df.wind_fc - _asof(wf, df.start.dt.floor("h"), da_cut)
    df["demand_fc"] = _asof(nd, df.start, T)

    lag = lambda c: df[c].shift(K)
    roll = lambda c, w: df[c].shift(K).rolling(w, min_periods=max(1, w // 2)).mean()
    F = pd.DataFrame({
        "niv_last": lag("niv"), "niv_mean_2h": roll("niv", 4), "niv_mean_24h": roll("niv", 48),
        "spread_last": lag("spread"), "spread_mean_2h": roll("spread", 4), "spread_mean_24h": roll("spread", 48),
        "wind_fc": df.wind_fc, "wind_rev": df.wind_rev, "demand_fc": df.demand_fc,
        "mid_mom": lag("mid") - roll("mid", 48),
    })
    local = df.start.dt.tz_convert("Europe/London")
    spl = (local.dt.hour * 2 + local.dt.minute // 30).astype(int)
    F["sp_sin"] = np.sin(2 * np.pi * spl / 48)
    F["sp_cos"] = np.cos(2 * np.pi * spl / 48)
    # trailing 28-day median spread for the same local half-hour, using complete earlier days only
    day = local.dt.date
    daily = pd.DataFrame({"day": day, "sp": spl, "s": df.spread}).pivot_table(index="day", columns="sp", values="s", aggfunc="mean")
    med = daily.shift(1).rolling(28, min_periods=14).median().stack()
    F["shape_28d"] = pd.Series(list(zip(day, spl))).map(med.to_dict()).to_numpy()

    out = pd.concat([df[["start", "sip", "mid", "niv", "spread"]], F[[f for f, _, _ in FEATURES]]], axis=1)
    out = out[out.start >= start].reset_index(drop=True)
    return out


if __name__ == "__main__":
    d = build()
    d.to_parquet(OUT / "dataset.parquet")
    print(d.shape, d.start.min(), d.start.max())
    print(d.isna().groupby(d.start.dt.year).mean().round(3).T.to_string())
    print(d.describe().T[["mean", "std", "min", "max"]].to_string())
