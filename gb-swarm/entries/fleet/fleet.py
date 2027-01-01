"""Hourly fleet state from the unit panel. Values describe the hour itself (outcomes): the caller lags them. Metered output is not used: it is published days later."""
import glob, hashlib, os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
COLS = ["u", "d", "sp", "pn", "mel", "offer1", "bid1", "offer_mwh", "bid_mwh", "offer_gbp", "bid_gbp"]
DEPTH = (500, 2000)


def _read(p, a, b):
    x = pd.read_parquet(p, columns=COLS)
    x["d"] = pd.to_datetime(x.d)
    return x[(x.d >= a) & (x.d < b)]


def _depth(t, price, room, n, high):
    """Price of the MW at each depth when units are taken in price order."""
    o = np.lexsort((price if high else -price, t))
    t, price, room = t[o], price[o], room[o]
    c = np.cumsum(room)
    first = np.r_[True, t[1:] != t[:-1]]
    c = c - np.maximum.accumulate(np.where(first, c - room, 0))
    out = []
    for q in DEPTH:
        k = c >= q
        i = np.flatnonzero(k & np.r_[True, ~(k[:-1] & (t[1:] == t[:-1]))])
        v = np.full(n, np.nan); v[t[i]] = price[i]
        out.append(v)
    return out


def _month(x, kind):
    x = x.assign(k=x.u.astype(str).map(kind))
    day = x.d.dt.tz_localize("Europe/London").dt.tz_convert("UTC").dt.tz_localize(None)
    x["t"] = day + pd.to_timedelta((x.sp.astype(int) - 1) * 30, unit="m")
    ts, t = np.unique(x.t.to_numpy("datetime64[ns]"), return_inverse=True)
    n = len(ts)
    f = lambda c: x[c].to_numpy(float)
    pn, mel, of, bd = np.nan_to_num(f("pn")), np.nan_to_num(f("mel")), f("offer1"), f("bid1")
    k = x.k.to_numpy(str)
    add = lambda v, m: np.bincount(t, np.where(m, np.nan_to_num(v), 0), n)
    gas, bat, ps = k == "CCGT", k == "BATTERY", k == "PS"
    run = gas & (pn > 20)
    up, dn = np.clip(mel - pn, 0, None), np.clip(pn, 0, None)
    O = pd.DataFrame(index=pd.DatetimeIndex(ts))
    O["head"], O["foot"], O["run"] = add(up, run), add(dn, run), add(np.ones(n * 0 + len(x)), run)
    O["idle"] = add(mel, gas & (pn <= 20))
    O["bat"], O["batmel"], O["ps"] = add(pn, bat), add(mel, bat), add(pn, ps)
    flex = run | ((pn > 20) & np.isin(k, ["COAL", "BIOMASS"])) | ps | bat | (k == "ENGINE")
    a = flex & (up > 1) & (of > 0) & (of < 9000)
    b = flex & (dn > 1) & (bd > -2000) & (bd != 0)
    O["up500"], O["up2000"] = _depth(t[a], of[a], up[a], n, True)
    O["dn500"], O["dn2000"] = _depth(t[b], bd[b], dn[b], n, False)
    for nm, m in (("g", gas), ("b", bat), ("p", ps)):
        O["ov_" + nm], O["bv_" + nm] = add(f("offer_mwh"), m), -add(f("bid_mwh"), m)
    O["ov"], O["bv"] = add(f("offer_mwh"), k != ""), -add(f("bid_mwh"), k != "")
    O["ogbp"], O["bgbp"] = add(f("offer_gbp"), k != ""), -add(f("bid_gbp"), k != "")
    O.loc[O.foot + O["idle"] <= 0] = np.nan                         # schedule missing: no value
    return O


def fleet(src):
    fs = sorted(glob.glob(f"{src}/plants/panel/*.parquet"))
    sig = "|".join(f"{p}:{os.path.getsize(p)}" for p in fs) + open(__file__).read()
    c = f"{HERE}/cache_{hashlib.sha1(sig.encode()).hexdigest()[:12]}.parquet"
    if os.path.exists(c):
        return pd.read_parquet(c)
    kind = pd.read_csv(f"{src}/plants/units.csv").set_index("u").kind
    out, key = [], ["u", "d", "sp"]
    for i, p in enumerate(fs):
        a = pd.Timestamp(os.path.basename(p)[:7]); b = a + pd.offsets.MonthBegin(1)
        x = pd.concat([_read(q, a, b) for q in fs[max(i - 1, 0):i + 2]], ignore_index=True)
        edge = x.duplicated(key, keep=False)
        x = pd.concat([x[~edge], x[edge].groupby(key, as_index=False).first()], ignore_index=True)
        if len(x):
            out.append(_month(x, kind))
    h = pd.concat(out).sort_index()
    h = h[~h.index.duplicated()].resample("h").mean()
    h.to_parquet(c + ".tmp"); os.replace(c + ".tmp", c)
    return h
