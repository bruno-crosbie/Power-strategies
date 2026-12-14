"""Build one row per half-hour with the features known at decision time (90 min before delivery).

Timing rules (the whole point of this file):
  * Decision time T = period start - 90 min.
  * Outturn for a period (SIP, NIV, MID, metered wind, demand) is public 30 min after the period ends,
    so at T the latest known period is the one that started 150 min before the target = 5 periods back.
  * Forecasts (WINDFOR, NDF, IMBALNGC) are matched on publish time: the latest vintage published at or before T.
  * The target period's own MID is never a feature: it is the price we trade at.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import data
from config import DATA, DECISION_LEAD, END, START

KNOWN_LAG = 5  # periods between the target and the latest period whose outturn is public at decision time


def _asof(vint: pd.DataFrame, targets: pd.Series, cutoff: pd.Series, hourly=False) -> np.ndarray:
    """Latest forecast value for each target published at or before its cutoff."""
    q = pd.DataFrame({"target": (targets.dt.floor("h") if hourly else targets).reset_index(drop=True), "cutoff": cutoff.reset_index(drop=True), "i": np.arange(len(targets))})
    q = q.sort_values("cutoff")
    v = vint.rename(columns={"publish": "cutoff"}).sort_values("cutoff")
    out = pd.merge_asof(q, v, on="cutoff", by="target", direction="backward")
    return out.sort_values("i")["value"].to_numpy()


def build(save=True) -> pd.DataFrame:
    grid = pd.DataFrame({"start": pd.date_range(START, END, freq="30min", inclusive="left")})
    df = grid
    for name in ("system_prices", "mid", "wind_outturn", "demand_outturn"):
        df = df.merge(data.load(name), on="start", how="left")
    df["spread"] = df.sip - df.mid                      # what a 1 MW long earns per MWh (SIP - MID)

    T = df.start - DECISION_LEAD
    wf, nd, ng = data.load("windfor"), data.load("ndf"), data.load("imbalngc")

    # ---- forward-looking forecasts for the target period, as published before T
    df["wind_fc"] = _asof(wf, df.start, T, hourly=True)
    da_cut = df.start.dt.tz_convert("Europe/London").dt.normalize().dt.tz_convert("UTC") - pd.Timedelta(hours=14)  # ~10:00 D-1
    df["wind_fc_da"] = _asof(wf, df.start, da_cut, hourly=True)
    df["wind_rev"] = df.wind_fc - df.wind_fc_da          # how far the wind forecast moved since day-ahead
    df["demand_fc"] = _asof(nd, df.start, T)
    df["ngc_imbal"] = _asof(ng, df.start, T)             # NESO's indicated imbalance for the target period

    # ---- forecast errors on periods already settled (forecast as it stood at their own decision time)
    df["wind_err"] = df.wind - df.wind_fc
    df["demand_err"] = df.demand - df.demand_fc

    k = KNOWN_LAG
    def lag(col, n=0):
        return df[col].shift(k + n)
    def roll(col, w, fn="mean"):
        return getattr(df[col].shift(k).rolling(w, min_periods=max(1, w // 2)), fn)()

    feats = {
        "niv_last": lag("niv"), "niv_prev": lag("niv", 1), "niv_mean_2h": roll("niv", 4), "niv_mean_24h": roll("niv", 48),
        "spread_last": lag("spread"), "spread_mean_2h": roll("spread", 4), "spread_mean_24h": roll("spread", 48),
        "spread_std_24h": roll("spread", 48, "std"),
        "sip_last": lag("sip"), "mid_last": lag("mid"), "mid_mean_24h": roll("mid", 48),
        "wind_err_last": lag("wind_err"), "wind_err_mean_2h": roll("wind_err", 4),
        "demand_err_last": lag("demand_err"), "demand_err_mean_2h": roll("demand_err", 4),
        "wind_fc": df.wind_fc, "wind_rev": df.wind_rev, "demand_fc": df.demand_fc, "ngc_imbal": df.ngc_imbal,
        "wind_share_fc": df.wind_fc / df.demand_fc,
    }
    local = df.start.dt.tz_convert("Europe/London")
    feats["sp"] = (local.dt.hour * 2 + local.dt.minute // 30).astype(int)   # 0..47 local half-hour of day
    feats["dow"] = local.dt.dayofweek
    feats["month"] = local.dt.month
    F = pd.DataFrame(feats)

    # ---- half-hour shape: trailing 28-day median of SIP - MID for the same half-hour, using days before today
    df["sp"] = F.sp
    df["day"] = local.dt.date
    daily = df.pivot_table(index="day", columns="sp", values="spread", aggfunc="mean")
    med = daily.shift(1).rolling(28, min_periods=14).median()
    pos = (daily.shift(1) > 0).astype(float).where(daily.shift(1).notna()).rolling(28, min_periods=14).mean()
    F["shape_median_28d"] = [med.at[d, s] if d in med.index and s in med.columns else np.nan for d, s in zip(df.day, df.sp)]
    F["shape_pos_frac_28d"] = [pos.at[d, s] if d in pos.index and s in pos.columns else np.nan for d, s in zip(df.day, df.sp)]

    out = pd.concat([df[["start", "sip", "mid", "niv", "spread"]], F], axis=1)
    if save:
        out.to_parquet(DATA / "features.parquet")
    return out


def load() -> pd.DataFrame:
    return pd.read_parquet(DATA / "features.parquet")


FEATURES = [c for c in ("niv_last niv_prev niv_mean_2h niv_mean_24h spread_last spread_mean_2h spread_mean_24h spread_std_24h "
                        "sip_last mid_last mid_mean_24h wind_err_last wind_err_mean_2h demand_err_last demand_err_mean_2h "
                        "wind_fc wind_rev demand_fc ngc_imbal wind_share_fc sp dow month shape_median_28d shape_pos_frac_28d").split()]

if __name__ == "__main__":
    f = build()
    print(f.describe().T.to_string())
