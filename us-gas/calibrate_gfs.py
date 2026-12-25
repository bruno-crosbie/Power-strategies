"""Fits the per-city correction from GFS temperature to station temperature and writes data/gfs_calibration.json.

Run once. The coefficients are then frozen, so that the live forecasts all use the same weather input.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import model as m

FIRST, LAST, SPLIT = "2024-12-01", "2026-12-11", "2025-12-01"
OUT = Path(__file__).resolve().parent / "data" / "gfs_calibration.json"


def fit(gfs, obs, days):
    out = {}
    for c in m.CITIES:
        ok = days[obs[c].reindex(days).notna()]
        out[c] = [round(float(x), 4) for x in np.polyfit(gfs[c][ok], obs[c][ok], 1)]
    return out


def error(gfs, obs, coef, days):
    temps = pd.DataFrame({c: gfs[c] * a + b for c, (a, b) in coef.items()}).loc[days]
    return (m.degree_days(temps) - m.degree_days(obs.loc[days])).abs().mean().round(2).to_dict()


def main():
    days = pd.date_range(FIRST, LAST)
    with ThreadPoolExecutor(12) as pool:
        gfs = pd.DataFrame(dict(zip(days, pool.map(m.gfs_day, days)))).T.dropna()
    obs = m.station_temps(FIRST).reindex(columns=list(m.CITIES))
    days = gfs.index[gfs.index.isin(m.degree_days(obs).dropna().index)]
    check = error(gfs, obs, fit(gfs, obs, days[days < SPLIT]), days[days >= SPLIT])
    OUT.write_text(json.dumps({"fitted_on": [FIRST, LAST], "days": len(days),
                               "daily_error_on_second_year": check, "cities": fit(gfs, obs, days)}, indent=1))
    print(check)


if __name__ == "__main__":
    main()
