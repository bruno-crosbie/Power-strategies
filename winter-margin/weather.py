"""Weather for the winter supply model.

  era5   hourly ERA5 at 27 places, winters since 1950/51    Open-Meteo archive files on AWS (CC BY 4.0)
  ens    ECMWF ensemble, 51 members, 15 days ahead, as issued at 00 UTC since October 2020    dynamical.org archive on AWS (CC BY 4.0)

  python weather.py era5 | ens
"""
from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path(os.environ.get("WINTER_DATA", Path(__file__).resolve().parent / "data")) / "raw"
D = pd.Timedelta(days=1)
# All British places lie in one storage tile of the forecast archive, so one forecast needs eight small reads
WIND = {"Moray Firth": (58.0, -2.75), "Seagreen": (56.5, -1.75), "Aberdeenshire": (57.5, -2.5), "Clyde": (55.5, -3.75), "Borders": (55.75, -2.5), "Dogger Bank": (54.75, 2.0),
        "Hornsea": (54.0, 1.75), "Triton Knoll": (53.5, 0.75), "East Anglia": (52.25, 2.5), "Thames": (51.5, 1.5), "Rampion": (50.75, -0.25), "Walney": (54.0, -3.5),
        "Gwynt y Mor": (53.5, -3.5), "South Wales": (51.75, -3.75)}
TEMP = {"London": (51.5, -0.25), "Birmingham": (52.5, -2.0), "Manchester": (53.5, -2.25), "Central Scotland": (55.75, -4.0), "Cardiff": (51.5, -3.25), "Newcastle": (55.0, -1.5)}
SOLAR = {"Hampshire": (51.0, -1.25), "East Anglia": (52.5, 0.75), "Midlands": (52.25, -1.5), "Lincolnshire": (53.0, -0.25)}
EWIND = {"North Sea coast": (54.0, 8.5), "Lower Saxony": (53.0, 9.5), "Saxony-Anhalt": (52.0, 11.5), "Holland": (52.5, 4.75), "Jutland": (56.0, 8.5)}
ETEMP = {"Cologne": (51.0, 7.0)}
FTEMP = {"Paris": (48.75, 2.25), "Nantes": (47.25, -1.5)}
GROUPS = {"wind": WIND, "ewind": EWIND, "temp": TEMP, "etemp": ETEMP, "ftemp": FTEMP, "solar": SOLAR}
N = {k: len(v) for k, v in GROUPS.items()}


def block(name, n, fs):
    """One archive file (a calendar year, or a chunk of 504 hours) at all places: dict of arrays hours x places."""
    from omfiles import OmFileReader

    def read(v, places):
        r = OmFileReader.from_fsspec(fs, f"openmeteo/data/copernicus_era5/{v}/{name}.om")
        return np.stack([r[round((90 + a) * 4), round((o + 180) * 4), 0:n] for a, o in places.values()], 1).astype("f4")
    out = {}
    for g in ("wind", "ewind"):
        out[g] = np.hypot(read("wind_u_component_100m", GROUPS[g]), read("wind_v_component_100m", GROUPS[g]))
    for g in ("temp", "etemp", "ftemp"):
        out[g] = read("temperature_2m", GROUPS[g])
    out["solar"] = read("shortwave_radiation", SOLAR)
    return out


def _file(job):
    """One process per file: a shared connection makes threads wait for each other."""
    import s3fs
    name, t0, n = job
    f = RAW / "era5" / f"{name}.npz"
    if not f.exists() or name >= "chunk_990":
        for k in range(4):
            try:
                o = block(name, n, s3fs.S3FileSystem(anon=True))
                break
            except Exception:
                if k == 3:
                    raise
                time.sleep(3)
        np.savez(f, t=pd.date_range(t0, periods=n, freq="h").values, **o)
    return f


def _chunks():
    import s3fs
    return sorted(int(x.split("_")[-1][:-3]) for x in s3fs.S3FileSystem(anon=True).ls("openmeteo/data/copernicus_era5/temperature_2m") if "chunk" in x)


def era5(first=1950):
    from concurrent.futures import ProcessPoolExecutor
    (RAW / "era5").mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(12) as ex:
        k = ex.submit(_chunks).result()
        jobs = [(f"year_{y}", f"{y}-01-01", 8784 if pd.Timestamp(y, 1, 1).is_leap_year else 8760) for y in range(first, 2022)]
        jobs += [(f"chunk_{c}", pd.Timestamp("1970-01-01") + pd.Timedelta(hours=504 * c), 504) for c in k]
        files = list(ex.map(_file, jobs))
    parts = []
    for f in files:
        z = np.load(f)
        parts.append((pd.DatetimeIndex(z["t"]), {g: z[g] for g in GROUPS}))
    t = pd.DatetimeIndex(np.concatenate([p[0].values for p in parts]))
    z = {g: np.concatenate([p[1][g] for p in parts]) for g in GROUPS}
    first_seen = ~t.duplicated()
    t, z = t[first_seen], {g: v[first_seen] for g, v in z.items()}
    keep = (t.month >= 9) | (t.month <= 4)
    ok = ~np.isnan(z["temp"]).any(1) & keep
    np.savez_compressed(RAW / "era5.npz", t=t.values[ok].astype("datetime64[h]"), **{g: z[g][ok] for g in z})
    print("era5", ok.sum(), "hours", t[ok][0], "to", t[ok][-1], flush=True)


def ens(first="2021-09-15", last=None, workers=4, every=False):
    import icechunk
    import xarray as xr
    repo = icechunk.Repository.open(icechunk.s3_storage(bucket="dynamical-ecmwf-ifs-ens", prefix="ecmwf-ifs-ens-forecast-15-day-0-25-degree/v0.1.0.icechunk", region="us-west-2", anonymous=True))
    ds = xr.open_zarr(repo.readonly_session("main").store, consolidated=False, chunks=None)
    runs = pd.DatetimeIndex(ds.init_time.values)
    (RAW / "ens").mkdir(parents=True, exist_ok=True)
    u, v, t2, sw = "wind_u_100m", "wind_v_100m", "temperature_2m", "downward_short_wave_radiation_flux_surface"

    def read(k, var, places):
        i = np.array([round((90 - a) * 4) for a, _ in places.values()])
        j = np.array([round((o + 180) * 4) for _, o in places.values()])
        x = ds[var].isel(init_time=k, latitude=slice(i.min(), i.max() + 1), longitude=slice(j.min(), j.max() + 1)).transpose("ensemble_member", "lead_time", "latitude", "longitude").values
        return x[..., i - i.min(), j - j.min()]

    def one(k):
        f, err = RAW / "ens" / f"{runs[k]:%F}.npz", None
        for a in range(4):
            try:
                o = {g: np.hypot(read(k, u, GROUPS[g]), read(k, v, GROUPS[g])).astype("f2") for g in ("wind", "ewind")}
                both = read(k, t2, {**TEMP})
                o["temp"], o["etemp"], o["ftemp"] = both.astype("f2"), read(k, t2, ETEMP).astype("f2"), read(k, t2, FTEMP).astype("f2")
                o["solar"] = read(k, sw, SOLAR).astype("f2")
                if np.isnan(o["temp"]).mean() > .02:
                    return f"{f.stem} incomplete"
                np.savez_compressed(str(f) + ".part.npz", **o)
                os.replace(str(f) + ".part.npz", f)
                return None
            except Exception as e:
                err = e
                time.sleep(2)
        return f"{f.stem} {err!r}"[:160]
    todo = [k for k, r in enumerate(runs) if r.hour == 0 and r >= pd.Timestamp(first) and (last is None or r < pd.Timestamp(last)) and (every or r.month >= 10 or r.month <= 3 or (r.month == 9 and r.day >= 15))
            and not (RAW / "ens" / f"{r:%F}.npz").exists()]
    with ThreadPoolExecutor(workers) as ex:
        notes = [n for n in ex.map(one, todo) if n]
    print(f"ens: {len(todo) - len(notes)} new runs", *notes[:5], sep="\n  ", flush=True)


if __name__ == "__main__":
    {"era5": era5, "ens": ens}[sys.argv[1]](*sys.argv[2:])
