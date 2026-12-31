"""Weather forecasts exactly as issued, from the dynamical.org archives on AWS (CC BY 4.0, no key).

  gefs   NOAA GEFS, 31 members, 3-hourly      00Z run public about 06:40 UTC
  ens    ECMWF ensemble, 51 members, 3-hourly 00Z run public about 08:45 UTC
  gfs    NOAA GFS, hourly                     00Z run public about 05:15 UTC
  aifs   ECMWF AIFS (AI model), 6-hourly      00Z run public about 05:30 UTC, wind at 100 m from early 2025

  python weather.py [first day]     download every missing run, reduce it to the sites, and store one small file per run
"""
from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter1d

from sites import SOLAR, TEMP, WIND

DATA = Path(__file__).resolve().parent / "data"
RAW = DATA / "raw"
STORES = {"gefs": ("dynamical-noaa-gefs", "noaa-gefs-forecast-35-day/v0.2.0.icechunk", 64),
          "ens": ("dynamical-ecmwf-ifs-ens", "ecmwf-ifs-ens-forecast-15-day-0-25-degree/v0.1.0.icechunk", 57),
          "gfs": ("dynamical-noaa-gfs", "noaa-gfs-forecast/v0.2.7.icechunk", 105),
          "aifs": ("dynamical-ecmwf-aifs-single", "ecmwf-aifs-single-forecast/v0.1.0.icechunk", 29)}
LEADS = {"gefs": np.arange(64) * 3, "ens": np.r_[np.arange(0, 145, 3), np.arange(150, 193, 6)], "gfs": np.arange(105), "aifs": np.arange(29) * 6}
STEP = {"gefs": 3, "ens": 3, "gfs": 1, "aifs": 6}
MEMBERS = {"gefs": 31, "ens": 51, "gfs": 1, "aifs": 1}
U, V, T2, SW = "wind_u_100m", "wind_v_100m", "temperature_2m", "downward_short_wave_radiation_flux_surface"

# One smooth power curve for a group of farms: rated at 11.5 m/s, blurred by 1.3 m/s for spread between turbines and grid averaging
_g = np.arange(0, 45.01, .1)
_p = np.clip((_g ** 3 - 27) / (11.5 ** 3 - 27), 0, 1)
_p[(_g < 3) | (_g > 27)] = 0
_curve = gaussian_filter1d(_p, 13)


def power_curve(v):
    return np.interp(v, _g, _curve)


# ---------------------------------------------------------------- download
def open_store(name):
    import icechunk
    import xarray as xr
    bucket, prefix, _ = STORES[name]
    repo = icechunk.Repository.open(icechunk.s3_storage(bucket=bucket, prefix=prefix, region="us-west-2", anonymous=True))
    return xr.open_zarr(repo.readonly_session("main").store, consolidated=False, chunks=None)


def download(name, first, last=None, workers=4):
    """Runs started at 00Z from `first`. A run whose last needed step is still empty is left for the next call."""
    ds = open_store(name)
    lat, lon = ds.latitude.values, ds.longitude.values
    at = {v: np.array([[abs(lat - a).argmin(), abs(lon - o).argmin()] for a, o in s.values()])
          for v, s in ((U, WIND), (V, WIND), (T2, TEMP), (SW, SOLAR))}
    runs = pd.DatetimeIndex(ds.init_time.values)
    (RAW / name).mkdir(parents=True, exist_ok=True)
    todo = [k for k, r in enumerate(runs) if r.hour == 0 and r >= pd.Timestamp(first) and (last is None or r <= pd.Timestamp(last))
            and not (RAW / name / f"{r:%Y-%m-%dT%H}.npz").exists()]

    def one(k):
        f, out, err = RAW / name / f"{runs[k]:%Y-%m-%dT%H}.npz", {}, None
        for a in range(4):
            try:
                for v, q in at.items():
                    (i0, j0), (i1, j1) = q.min(0), q.max(0) + 1
                    x = ds[v].isel(init_time=k, lead_time=slice(0, STORES[name][2]), latitude=slice(i0, i1), longitude=slice(j0, j1))
                    x = x.transpose(..., "lead_time", "latitude", "longitude").values
                    out[v] = x[..., q[:, 0] - i0, q[:, 1] - j0].astype("f4" if v == SW else "f2")
                fresh = runs[k] > pd.Timestamp.now() - pd.Timedelta(days=3)
                if fresh and np.isnan(out[T2][..., LEADS[name] <= 72, :]).any():
                    return f"{f.stem} not complete yet"
                np.savez_compressed(str(f) + ".part.npz", **out)
                os.replace(str(f) + ".part.npz", f)
                return None
            except Exception as e:                                         # network faults: try again
                err = e
                time.sleep(3)
        return f"{f.stem} {err!r}"[:200]

    with ThreadPoolExecutor(workers) as ex:
        notes = [n for n in ex.map(one, todo) if n]
    print(f"{name}: {len(todo) - len(notes)} new runs", *notes[:5], sep="\n  ", flush=True)


# ---------------------------------------------------------------- features on the delivery-day grid
# Every array is day x slot, where slot s is the UTC hour starting at 23:00 on D-1 plus s. A UK local day always fits in 26 slots.
def slots(days):
    t = (days.tz_localize("UTC") - pd.Timedelta(hours=1)).values[:, None] + np.arange(26) * np.timedelta64(1, "h")
    idx = pd.DatetimeIndex(t.ravel(), tz="UTC")
    local = idx.tz_convert("Europe/London").tz_localize(None).normalize().values.reshape(t.shape)
    return idx, local == days.values[:, None]


def cos_zenith(t, lat, lon):
    t = pd.DatetimeIndex(np.asarray(t).ravel())
    doy, h = t.dayofyear.values, t.hour.values + t.minute.values / 60
    g = 2 * np.pi * (doy - 81) / 365
    dec, eot = np.radians(23.45) * np.sin(g), 9.87 * np.sin(2 * g) - 7.53 * np.cos(g) - 1.5 * np.sin(g)
    ha, la = np.radians(15 * (h + lon / 15 + eot / 60 - 12)), np.radians(lat)
    return np.clip(np.sin(la) * np.sin(dec) + np.cos(la) * np.cos(dec) * np.cos(ha), 0, None)


def features(name, days, lag):
    """Site power by member, temperature and hourly radiation for each delivery day, from the 00Z run of day D-1-lag."""
    lead, H = LEADS[name], np.arange(23, 49) + 24 * lag
    n, mem = len(days), MEMBERS[name]
    pw = np.full((n, mem, 26, len(WIND)), np.nan, "f4")
    temp = np.full((n, 26, len(TEMP)), np.nan, "f4")
    rad, rad_sd = (np.full((n, 26, len(SOLAR)), np.nan, "f4") for _ in range(2))
    for a, d in enumerate(days):
        f = RAW / name / f"{d - pd.Timedelta(days=1 + lag):%Y-%m-%d}T00.npz"
        if not f.exists():
            continue
        z = np.load(f)
        sp, t, s = np.hypot(z[U].astype("f4"), z[V].astype("f4")), z[T2].astype("f4"), z[SW]
        if sp.ndim == 2:
            sp, t, s = sp[None], t[None], s[None]
        if name == "gefs":                                                # published as means since the last 6-hour mark
            even = s[:, 2::2]
            s[:, 2::2] = np.clip(2 * even - s[:, 1::2][:, :even.shape[1]], 0, None)
        if name == "gfs":                                                 # the same, hourly
            r = ((np.arange(s.shape[1]) - 1) % 6 + 1)[None, :, None]
            s = np.where(r > 1, np.clip(r * s - (r - 1) * np.roll(s, 1, 1), 0, None), s)
        ll = lead[:sp.shape[1]]
        i = np.clip(np.searchsorted(ll, H, side="right") - 1, 0, len(ll) - 2)
        w = ((H - ll[i]) / (ll[i + 1] - ll[i]))[None, :, None]
        pw[a] = power_curve(sp[:, i] * (1 - w) + sp[:, i + 1] * w)
        temp[a] = (t[:, i] * (1 - w) + t[:, i + 1] * w).mean(0)
        k = np.clip(np.searchsorted(ll, H, side="right"), 0, len(ll) - 1)   # radiation is the mean over the step that ends at this lead
        rad[a], rad_sd[a] = s[:, k].mean(0) / 1000, s[:, k].std(0) / 1000
    return {"pw": pw, "temp": temp, "rad": _hourly(rad, days, STEP[name]), "rad_sd": rad_sd}


def _hourly(rad, days, k):
    """Share each multi-hour radiation mean between its hours in proportion to a clear sky."""
    if k == 1:
        return rad
    idx, ok = slots(days)
    t, hod, h1 = idx.tz_localize(None).values.reshape(ok.shape), (np.arange(26) - 1) % 24, np.timedelta64(1, "h")
    half, out = np.timedelta64(30, "m"), np.empty_like(rad)
    for j, (la, lo) in enumerate(SOLAR.values()):
        clear = cos_zenith(t + half, la, lo).reshape(ok.shape) ** 1.15
        mean = sum(cos_zenith(t - (hod % k * h1)[None] + half + q * h1, la, lo).reshape(ok.shape) ** 1.15 for q in range(k)) / k
        out[..., j] = np.where(mean > .01, np.clip(rad[..., j] / np.maximum(mean, .02), 0, 1.3) * clear, 0)
        out[..., j][np.isnan(rad[..., j])] = np.nan
    return out


if __name__ == "__main__":
    start = sys.argv[1] if len(sys.argv) > 1 else "2020-12-20"
    for m in STORES:
        download(m, start)
