"""Morning satellite surprise -> afternoon solar. All inputs are ones available at 11:00 London on the day.

Rows are days. 2024 fits every coefficient, 2025 is the validation year, 2026 is the hold-out.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import nnls

DATA = Path(__file__).resolve().parent / "data"
LONDON = "Europe/London"
DECIDE = 11                 # decision hour, London
SAT_DELAY_MIN = 30          # a satellite hour counts only if it ended this long before the decision
AFTERNOON = (12, 16)        # delivery window, London
BIAS_DAYS, BIAS_LAG = 28, 3


def _local(idx):
    return idx.tz_convert(LONDON)


def _day(idx):
    return _local(idx).tz_localize(None).normalize()


def half_hours():
    """One row per half-hour: NESO's two forecast vintages, output on NESO's capacity basis."""
    f = pd.read_pickle(DATA / "forecasts.pkl")
    day = _day(pd.DatetimeIndex(f.t))
    dec = (day + pd.Timedelta(hours=DECIDE)).tz_localize(LONDON).tz_convert("UTC")
    ahead = (day - pd.Timedelta(hours=15)).tz_localize(LONDON).tz_convert("UTC")        # 09:00 the day before
    issued = pd.DatetimeIndex(f.issued)
    keep = lambda ok, n: f[ok].sort_values("issued").drop_duplicates("t", keep="last").set_index("t")[["f", "cap"]].add_suffix(n)
    h = keep(issued <= ahead, "_da").join(keep(issued <= dec, "_now"), how="inner").sort_index()
    o = pd.read_pickle(DATA / "outturn.pkl")
    h = h.join(o, how="inner").dropna()
    # The output estimate is revised later with capacity nobody knew about on the day, so scale it back.
    h["y"] = h.out * h.cap_da / h.out_cap
    return h


def satellite_mw(h, name="satellite", fit=None):
    """Turn sunlight at 18 places into GB solar MW. Weights are non-negative, fitted on 2024 only."""
    s = pd.read_pickle(DATA / f"{name}.pkl").astype(float)
    s.index = s.index - pd.Timedelta(hours=1)                                          # stamp by hour start
    hh = h.groupby(h.index.floor("h")).agg(y=("y", "mean"), cap=("cap_da", "mean"), n=("y", "size"))
    d = hh[hh.n == 2].join(s.dropna(), how="inner")
    cf = d.y / d.cap
    key = lambda i: [i.month, i.hour]
    if fit is None:
        tr = d.index.year == 2024
        w, _ = nnls(d.loc[tr, s.columns].values, cf[tr].values)
        raw = d[s.columns].values @ w
        g = pd.DataFrame({"a": cf[tr].values, "b": raw[tr]}).groupby([d.index[tr].month, d.index[tr].hour]).sum()
        ratio = ((g.a + 0.2) / (g.b + 0.2)).clip(0.5, 1.6)                              # sun angle vs tilted panels
        fit = (w, ratio)
    w, ratio = fit
    k = pd.MultiIndex.from_arrays(key(d.index))
    d["sat"] = (d[s.columns].values @ w) * ratio.reindex(k).fillna(1).values * d.cap
    return d[["sat", "y"]], fit


def days(name="satellite", fit=None):
    h = half_hours()
    sat, fit = satellite_mw(h, name, fit)
    hh = h.groupby(h.index.floor("h"))[["f_da", "f_now", "y"]].mean().join(sat.sat, how="inner")
    loc = _local(hh.index)
    hh["day"] = _day(hh.index)
    seen = loc.hour + 1 + SAT_DELAY_MIN / 60 <= DECIDE                                  # the hour has ended and arrived
    m = hh[seen & (loc.hour >= 7)].groupby("day").agg(sat_m=("sat", "mean"), fda_m=("f_da", "mean"), y_m=("y", "mean"))
    a = hh[(loc.hour >= AFTERNOON[0]) & (loc.hour < AFTERNOON[1])].groupby("day").agg(
        n=("y", "size"), y=("y", "mean"), f_da=("f_da", "mean"), f_now=("f_now", "mean"))
    d = m.join(a[a.n == AFTERNOON[1] - AFTERNOON[0]], how="inner")
    d["surprise"] = d.sat_m - d.fda_m                                                  # what the satellite saw
    d["meter"] = d.y_m - d.fda_m                                                       # best case: true morning output
    d["update"] = d.f_now - d.f_da                                                     # NESO's own revision
    err = (d.y - d.f_da).asfreq("D")
    d["bias"] = err.rolling(BIAS_DAYS, min_periods=14).mean().shift(BIAS_LAG).reindex(d.index)
    return d.dropna(), fit


SETS = {"neso_corrected": ["update", "bias"], "with_satellite": ["update", "bias", "surprise"],
        "with_meter": ["update", "bias", "meter"]}


def ols(x, y):
    x = np.column_stack([np.ones(len(x)), x])
    return np.linalg.lstsq(x, y, rcond=None)[0]


def predict(d, train_end="2024-12-31", coef=None):
    coef = coef or {k: ols(d.loc[:train_end, c].values, (d.y - d.f_da).loc[:train_end].values) for k, c in SETS.items()}
    p = pd.DataFrame({"neso_day_before": d.f_da, "neso_11am": d.f_now})
    for k, c in SETS.items():
        p[k] = d.f_da + coef[k][0] + d[c].values @ coef[k][1:]
    return p.clip(lower=0), coef


def score(d, p, year):
    y = d.y.loc[year]
    e = p.loc[year].sub(y, axis=0)
    out = pd.DataFrame({"mae_mw": e.abs().mean(), "rmse_mw": (e ** 2).mean() ** 0.5, "bias_mw": e.mean()})
    gain = e.neso_corrected.abs() - e.with_satellite.abs()
    return out.round(0), {"days": len(y), "gain_mw": round(gain.mean(), 1), "t": round(gain.mean() / gain.std() * len(gain) ** 0.5, 2)}


if __name__ == "__main__":
    d, fit = days()
    p, coef = predict(d)
    print({k: v.round(3).tolist() for k, v in coef.items()})
    from data import POINTS
    print("weights", {k: round(float(x) * 1e4, 1) for k, x in zip(POINTS, fit[0]) if x > 0})
    x = d.loc["2025"]; print("morning sat vs output corr 2025", round(x.sat_m.corr(x.y_m), 4), "MAE", round((x.sat_m - x.y_m).abs().mean()))
    print("surprise->afternoon error corr 2025", round(x.surprise.corr(x.y - x.f_da), 3), "vs 11am error", round(x.surprise.corr(x.y - x.f_now), 3))
    for yr in ("2024", "2025"):
        a, g = score(d, p, yr); print(yr, g); print(a)
