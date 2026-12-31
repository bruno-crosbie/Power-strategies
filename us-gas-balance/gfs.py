"""State temperatures from the NOAA GFS forecast, for the days that the observed state series has not reached.

The 12 h and 24 h steps of the 00Z run are near dawn and early evening across the US. Each state's daily mean and minimum is a
linear fit on these two and the same two of the day before, because the observed day closes in the morning. Values are averaged over
the 1 degree grid points inside the state. `python gfs.py` fits it and tests it.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

HTTP = requests.Session()
HTTP.mount("https://", HTTPAdapter(pool_maxsize=16, max_retries=Retry(6, backoff_factor=0.5, status_forcelist=(500, 502, 503, 504))))
URL = "https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{d}/00/atmos/gfs.t00z.pgrb2.1p00.f{h:03d}"
FILE = Path(__file__).resolve().parent / "data" / "gfs_states.json"
LAT, LON = np.arange(50, 23, -1), np.arange(-126, -65)


def box(day, lead, session=HTTP):
    """2 m temperature (C) over the lower 48 states on the 1 degree grid, or None if the run is not published."""
    import eccodes
    url = URL.format(d=pd.Timestamp(day).strftime("%Y%m%d"), h=lead)
    r = session.get(url + ".idx", timeout=60)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    lines = r.text.splitlines()
    i = next(n for n, line in enumerate(lines) if ":TMP:2 m above ground:" in line)
    lo, hi = int(lines[i].split(":")[1]), int(lines[i + 1].split(":")[1]) - 1
    g = session.get(url, headers={"Range": f"bytes={lo}-{hi}"}, timeout=60)
    g.raise_for_status()
    msg = eccodes.codes_new_from_message(g.content)
    try:
        grid = eccodes.codes_get_values(msg).reshape(181, 360) - 273.15
    finally:
        eccodes.codes_release(msg)
    return grid[np.ix_(90 - LAT, LON % 360)].astype(np.float32)


def pair(day):
    a, b = box(day, 12), box(day, 24)
    return None if a is None or b is None else np.stack([a, b])


def states(day):
    """(mean, minimum) temperature of each state on one day."""
    p, q = pair(day), pair(pd.Timestamp(day) - pd.Timedelta(days=1))
    if p is None or q is None:
        return None
    c = json.loads(FILE.read_text())["states"]
    out = [{}, {}]
    for s, v in c.items():
        x = np.array([1, *(np.mean([a[k][i, j] for i, j in v["points"]]) for a in (p, q) for k in (0, 1))])
        for o, name in zip(out, ("mean", "min")):
            o[s] = float(x @ v[name])
    return pd.Series(out[0]), pd.Series(out[1])


def inside(x, y, ring):
    hit, n = False, len(ring)
    for a in range(n):
        (x1, y1), (x2, y2) = ring[a], ring[a - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def download(first, last, path):
    days = pd.date_range(first, last)
    with ThreadPoolExecutor(12) as pool:
        got = list(pool.map(pair, days))
    ok = [i for i, g in enumerate(got) if g is not None]
    np.savez_compressed(path, days=days[ok].values.astype("datetime64[D]"), t=np.stack([got[i] for i in ok]))


def fit(path, rings, mean, low, split):
    """rings: state code to list of polygons. Fits on days before `split`, reports the error after it, then refits on all."""
    z = np.load(path)
    days, t = pd.DatetimeIndex(z["days"]), z["t"]
    ok = days.isin(mean.index)
    ok &= np.r_[False, np.diff(days) == np.timedelta64(1, "D")]
    t = np.concatenate([t, np.roll(t, 1, axis=0)], axis=1)          # steps 0 and 1 today, 2 and 3 yesterday
    days, t = days[ok], t[ok]
    out, err = {}, []
    for s, polys in rings.items():
        pts = [(i, j) for i, la in enumerate(LAT) for j, lo in enumerate(LON) if any(inside(lo, la, p) for p in polys)]
        if len(pts) < 2:                                # small states: the four nearest grid points
            c = np.mean(max(polys, key=len), axis=0)
            pts = sorted(((i, j) for i in range(len(LAT)) for j in range(len(LON))), key=lambda q: (LON[q[1]] - c[0]) ** 2 + (LAT[q[0]] - c[1]) ** 2)[:4]
        x = np.column_stack([np.ones(len(days))] + [np.mean([t[:, k, i, j] for i, j in pts], axis=0) for k in range(4)])
        row = {"points": [[int(i), int(j)] for i, j in pts]}
        for name, y in (("mean", mean), ("min", low)):
            v = y.loc[days, s].values
            a = days < split
            b = np.linalg.lstsq(x[a], v[a], rcond=None)[0]
            err.append((s, name, np.abs(v[~a] - x[~a] @ b).mean()))
            row[name] = [round(float(q), 4) for q in np.linalg.lstsq(x, v, rcond=None)[0]]
        out[s] = row
    e = pd.DataFrame(err, columns=["s", "what", "e"])
    FILE.write_text(json.dumps({"fitted_on": [str(days[0].date()), str(days[-1].date())], "error_C_on_held_out_days": e.groupby("what").e.mean().round(2).to_dict(), "states": out}))
    return e
