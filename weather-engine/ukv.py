"""Met Office UKV (2 km, UK) from the open archive on AWS, 03Z run: wind at 100 m at every farm, sunshine and temperature at 32 points.

Met Office data, CC BY-SA 4.0. The bucket keeps two years, from 24 December 2024. The 03Z run is public at about 06:45 UTC.
  python ukv.py FIRST [LAST] [PROCESSES]
"""
from __future__ import annotations

import io
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import weather
from farms import FARMS, SUN

OUT = weather.DATA / "detail" / "ukv"
BUCKET = "met-office-atmospheric-model-data"
LEADS = np.arange(3, 46)                                                        # hours after 03Z: 06Z today to 00Z the day after tomorrow
_fs = None
KIND = {"v": "wind_speed_on_height_levels", "sw": "radiation_flux_in_shortwave_total_downward_at_surface", "t": "temperature_at_screen_level"}


def project(lat, lon, lat0=54.9, lon0=-2.5, a=6378137., b=6356752.31414036):
    """Lambert azimuthal equal area, ellipsoid (Snyder 24-17 to 24-19)."""
    e2 = 1 - (b / a) ** 2
    e = np.sqrt(e2)
    q = lambda s: (1 - e2) * (s / (1 - e2 * s ** 2) - np.log((1 - e * s) / (1 + e * s)) / (2 * e))
    s, s0, l = np.sin(np.radians(lat)), np.sin(np.radians(lat0)), np.radians(np.asarray(lon) - lon0)
    qp, rq = q(1.), a * np.sqrt(q(1.) / 2)
    B, B0 = np.arcsin(q(s) / qp), np.arcsin(q(s0) / qp)
    d = a * np.cos(np.radians(lat0)) / np.sqrt(1 - e2 * s0 ** 2) / (rq * np.cos(B0))
    k = rq * np.sqrt(2 / (1 + np.sin(B0) * np.sin(B) + np.cos(B0) * np.cos(B) * np.cos(l)))
    return k * d * np.cos(B) * np.sin(l), k / d * (np.cos(B0) * np.sin(B) - np.sin(B0) * np.cos(B) * np.cos(l))


def cells(pts):
    x, y = project(np.array([p[0] for p in pts]), np.array([p[1] for p in pts]))
    return np.clip(np.round((y + 1036000) / 2000).astype(int), 1, 968), np.clip(np.round((x + 1158000) / 2000).astype(int), 1, 1040)


def fetch(kind, run, h):
    """3 x 3 cell average at each point."""
    import h5py
    import s3fs
    global _fs
    fs = _fs = _fs or s3fs.S3FileSystem(anon=True, client_kwargs={"region_name": "eu-west-2"}, config_kwargs={"read_timeout": 30, "retries": {"max_attempts": 5}})
    p = f"{BUCKET}/uk-deterministic-2km/{run:%Y%m%dT%H%MZ}/{run + pd.Timedelta(hours=int(h)):%Y%m%dT%H%MZ}-PT{h:04d}H00M-{KIND[kind]}.nc"
    i, j = cells((FARMS if kind == "v" else SUN).values())
    src = fs.open(p, "rb", block_size=131072, cache_type="blockcache", cache_options={"maxblocks": 64}) if kind == "v" else io.BytesIO(fs.cat_file(p))
    with src, h5py.File(src) as f:
        d = next(v for v in f.values() if v.ndim >= 2 and v.shape[-2:] == (970, 1042))
        lev = int(abs(f["height"][:] - 100).argmin()) if kind == "v" else None
        size, got, out = 128, {}, np.empty(len(i), "f4")
        for n, (a, b) in enumerate(zip(i, j)):
            total = []
            for r in range(a - 1, a + 2):
                for c in range(b - 1, b + 2):
                    k = r // size, c // size
                    if k not in got:
                        s = slice(k[0] * size, (k[0] + 1) * size), slice(k[1] * size, (k[1] + 1) * size)
                        got[k] = d[(lev, *s)] if kind == "v" else d[s]
                    total.append(got[k][r % size, c % size])
            out[n] = np.mean(total)
    return out


def one(run):
    f = OUT / f"{run:%Y-%m-%dT%H}.npz"
    out, bad = {k: np.full((len(LEADS), len(FARMS) if k == "v" else len(SUN)), np.nan, "f4") for k in KIND}, 0
    for n, h in enumerate(LEADS):
        for k in KIND:
            if k == "sw" and (run + pd.Timedelta(hours=int(h))).hour in (21, 22, 23, 0, 1, 2):
                out[k][n] = 0
                continue
            for a in range(3):
                try:
                    out[k][n] = fetch(k, run, h)
                    break
                except FileNotFoundError:
                    bad += 1
                    break
                except Exception as e:
                    if a == 2:
                        bad += 1
                        print(run, k, h, repr(e)[:150], flush=True)
                    time.sleep(2 ** a)
    if bad > 20 and run > pd.Timestamp.now() - pd.Timedelta(days=2):
        return f"{run} not complete yet"
    np.savez_compressed(str(f) + ".part.npz", **out)
    os.replace(str(f) + ".part.npz", f)
    return f"{run} {bad} missing" if bad else None


def download(first, last=None, workers=16):
    OUT.mkdir(parents=True, exist_ok=True)
    last = pd.Timestamp(last) if last else pd.Timestamp.now().normalize()
    runs = [d + pd.Timedelta(hours=3) for d in pd.date_range(max(pd.Timestamp(first), pd.Timestamp("2024-12-25"), pd.Timestamp.now().normalize() - pd.Timedelta(days=730)), last)]
    runs = [r for r in runs if not (OUT / f"{r:%Y-%m-%dT%H}.npz").exists()]
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for n, r in enumerate(ex.map(one, runs), 1):
            if r or n % 20 == 0:
                print("ukv", n, "of", len(runs), f"{time.time() - t0:.0f}s", r or "", flush=True)


if __name__ == "__main__":
    a = sys.argv
    download(a[1], a[2] if len(a) > 2 and a[2] != "-" else None, int(a[3]) if len(a) > 3 else 16)
