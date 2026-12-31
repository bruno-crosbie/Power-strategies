"""Wind speed at 100 m at 13 points over the Scottish wind fleet, exactly as forecast: ECMWF ensemble, 51 members, midnight run, from the dynamical.org
archive on AWS (CC BY 4.0, no key).

  python winds.py 2023-06-01        fetch every missing run, one small file each
"""
from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from fetch import DATA

SITES = {   # name: (lat, lon, zone)
    "Shetland": (60.25, -1.27, 0), "Caithness": (58.45, -3.6, 0), "Moray Firth": (58.15, -2.8, 0), "Central Highlands": (57.2, -4.4, 0), "Aberdeenshire": (57.4, -2.9, 0),
    "Seagreen": (56.6, -1.75, 1), "Perthshire": (56.57, -3.85, 1), "Argyll": (56.0, -5.3, 2), "Forth offshore": (56.35, -2.2, 3), "Whitelee": (55.68, -4.27, 3), "Clyde": (55.46, -3.65, 3),
    "Galloway": (55.1, -4.6, 3), "Borders": (55.85, -2.6, 3)}
HOURS = np.r_[np.arange(0, 145, 3), np.arange(150, 241, 6)][:63]         # steps kept, to 228 hours
OUT = DATA / "ens"


def store():
    import icechunk
    import xarray as xr
    r = icechunk.Repository.open(icechunk.s3_storage(bucket="dynamical-ecmwf-ifs-ens", prefix="ecmwf-ifs-ens-forecast-15-day-0-25-degree/v0.1.0.icechunk", region="us-west-2", anonymous=True))
    return xr.open_zarr(r.readonly_session("main").store, consolidated=False, chunks=None)


def update(first, workers=5):
    ds = store()
    la, lo = ds.latitude.values, ds.longitude.values
    q = np.array([[abs(la - a).argmin(), abs(lo - o).argmin()] for a, o, _ in SITES.values()])
    (i0, j0), (i1, j1) = q.min(0), q.max(0) + 1
    runs = pd.DatetimeIndex(ds.init_time.values)
    OUT.mkdir(parents=True, exist_ok=True)
    todo = [k for k, r in enumerate(runs) if r.hour == 0 and r >= pd.Timestamp(first) and not (OUT / f"{r:%Y-%m-%d}.npy").exists()]

    def one(k):
        for a in range(5):
            try:
                x = [ds[v].isel(init_time=k, lead_time=slice(0, 63), latitude=slice(i0, i1), longitude=slice(j0, j1)).values[..., q[:, 0] - i0, q[:, 1] - j0] for v in ("wind_u_100m", "wind_v_100m")]
                s = np.hypot(*x).astype("f2")                          # step x member x site
                if np.isnan(s[HOURS <= 192]).any() and runs[k] > pd.Timestamp.now() - pd.Timedelta(days=2):
                    return
                f = OUT / f"{runs[k]:%Y-%m-%d}.npy"
                np.save(str(f) + ".part.npy", s)
                os.replace(str(f) + ".part.npy", f)
                return
            except Exception as e:                                     # network faults: try again
                err = e
                time.sleep(3)
        print(runs[k], repr(err)[:150], flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo[::-1]))
    print(len(todo), "runs wanted,", len(list(OUT.glob("*.npy"))), "held", flush=True)


if __name__ == "__main__":
    update(sys.argv[1])
