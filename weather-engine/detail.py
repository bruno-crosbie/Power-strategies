"""More detail from the same forecast archives: wind at every metered farm, sunshine at 32 points, more runs per day, and two more models.

  gefs, ens         00Z, members kept as farm output (0 to 1), plus mean speed, direction and 10 m speed
  gfs, aifs         00, 06, 12 and 18Z
  aifsens           ECMWF AIFS ensemble, 51 members, from July 2025
  python detail.py NAME FIRST [LAST] [WORKERS] [HOURS]
"""
from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

import weather
from farms import FARMS, SUN

OUT = weather.DATA / "detail"
STORES = {**weather.STORES, "aifsens": ("dynamical-ecmwf-aifs-ens", "ecmwf-aifs-ens-forecast/v0.1.0.icechunk", 0)}
STEP = {"gefs": 3, "ens": 3, "gfs": 1, "aifs": 6, "aifsens": 6}
LAST = 72                                                                       # hours ahead kept
HOURS = {"gefs": (0,), "ens": (0,), "gfs": (0, 6, 12, 18), "aifs": (0, 6, 12, 18), "aifsens": (0,)}
F = np.array([v[:2] for v in FARMS.values()])
S = np.array(list(SUN.values()))


def leads(name):
    return np.arange(0, LAST + 1, STEP[name])


def open_store(name):
    import icechunk
    import xarray as xr
    b, p, _ = STORES[name]
    r = icechunk.Repository.open(icechunk.s3_storage(bucket=b, prefix=p, region="us-west-2", anonymous=True))
    return xr.open_zarr(r.readonly_session("main").store, consolidated=False, chunks=None)


def reduce(name, get):
    """`get(variable, points)` returns (member, lead, point) or (lead, point)."""
    u, v = get(weather.U, F), get(weather.V, F)
    sp = np.hypot(u, v)
    a, b = get("wind_u_10m", F), get("wind_v_10m", F)
    sw, t = get(weather.SW, S), get(weather.T2, S)
    lo = np.hypot(a, b)
    if sp.ndim == 2:
        return dict(v=sp.astype("f2"), dir=np.arctan2(u, v).astype("f2"), v10=lo.astype("f2"), sw=sw.astype("f2"), t=t.astype("f2"))
    p = weather.power_curve(np.nan_to_num(sp))
    p[~np.isfinite(sp)] = np.nan
    return dict(p=np.where(np.isfinite(p), np.round(p * 250), 255).astype("u1"), v=sp.mean(0).astype("f2"), sd=sp.std(0).astype("f2"), dir=np.arctan2(u.mean(0), v.mean(0)).astype("f2"),
                v10=lo.mean(0).astype("f2"), sw=sw.mean(0).astype("f2"), sw_sd=sw.std(0).astype("f2"), t=t.mean(0).astype("f2"))


def download(name, first, last=None, workers=4, hours=None):
    ds = open_store(name)
    la, lo = ds.latitude.values, ds.longitude.values
    lead = (ds.lead_time.values / np.timedelta64(1, "h")).astype(int)
    keep = [int(np.where(lead == h)[0][0]) for h in leads(name)]
    runs = pd.DatetimeIndex(ds.init_time.values)
    (OUT / name).mkdir(parents=True, exist_ok=True)
    f = lambda r: OUT / name / f"{r:%Y-%m-%dT%H}.npz"
    todo = [k for k, r in enumerate(runs) if r.hour in (hours or HOURS[name]) and r >= pd.Timestamp(first) and (last is None or r <= pd.Timestamp(last)) and not f(r).exists()]

    def one(k):
        def get(var, pts):
            i, j = np.array([abs(la - a).argmin() for a in pts[:, 0]]), np.array([abs(lo - b).argmin() for b in pts[:, 1]])
            x = ds[var].isel(init_time=k, lead_time=slice(0, max(keep) + 1), latitude=slice(i.min(), i.max() + 1), longitude=slice(j.min(), j.max() + 1))
            x = x.transpose(..., "lead_time", "latitude", "longitude").values[..., i - i.min(), j - j.min()]
            return x[..., keep, :]
        err = None
        for a in range(4):
            try:
                o = reduce(name, get)
                if runs[k] > pd.Timestamp.now() - pd.Timedelta(days=3) and np.isnan(o["v"][1:]).any():
                    return f"{runs[k]} not complete yet"
                np.savez_compressed(str(f(runs[k])) + ".part.npz", **o)
                os.replace(str(f(runs[k])) + ".part.npz", f(runs[k]))
                return None
            except Exception as e:
                err = e
                time.sleep(2 ** a)
        return f"{runs[k]} {err}"

    t0 = time.time()
    with ThreadPoolExecutor(workers) as ex:
        for n, r in enumerate(ex.map(one, todo), 1):
            if r or n % 100 == 0:
                print(name, n, "of", len(todo), f"{time.time() - t0:.0f}s", r or "", flush=True)
    print(name, len(todo), "runs", flush=True)


if __name__ == "__main__":
    a = sys.argv
    download(a[1], a[2], a[3] if len(a) > 3 and a[3] != "-" else None, int(a[4]) if len(a) > 4 else 4, [int(x) for x in a[5].split(",")] if len(a) > 5 else None)
