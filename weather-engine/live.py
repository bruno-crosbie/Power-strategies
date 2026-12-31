"""One live step: fetch new runs and outturn, refit everything on the last 600 days, publish the forecast and keep a record.

  docs/weather/data/latest.json          what the page and the other models read
  results/live/YYYY-MM.csv               every forecast as it was first made, never rewritten

Forecasts are kept at three moments: before the day-ahead auction (09:00 UK inputs), after the ECMWF run (12:00 inputs) and within the day (2 hours ahead).

  python live.py 1      version 1: wind at 27 sites
  python live.py 2      version 2: wind at 99 farms, two more weather models, farms' declared output
Both write to the same record under their own version number. The last one to run is the forecast that is published.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import detail
import market
import model
import nowcast
import study
import study2
import ukv
import units
import weather
from farms import FARMS, REGION

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs" / "weather" / "data"
BOOK = HERE / "results" / "live"
UK, WINDOW = "Europe/London", 600
TARGETS = ("wind", "solar", "demand", "residual")
BIG = {"wind": 1500, "solar": 1000, "demand": 1000, "residual": 1500}          # MW counted as a large operator miss
Q = {"q05": 0, "q10": 1, "q25": 4, "q50": 9, "q75": 14, "q90": 17, "q95": 18}


def have(name, day, version=1):
    return ((detail.OUT if version == 2 else weather.RAW) / name / f"{day:%Y-%m-%d}T00.npz").exists()


def rows(fr, o, name, days):
    """Tidy hourly rows of one target for the chosen delivery days."""
    x, at = o[name], np.isin(fr.days, days)
    t = fr.idx.values.reshape(fr.ok.shape)[at]
    ok = fr.ok[at]
    q = x["q"][at]
    big = BIG[name]
    d = {"t": t[ok], "target": name, "op": x["op"][at][ok], "p": x["p"][at][ok], "miss": x["miss"][at][ok], "conf": x["conf"][at][ok]}
    d |= {k: q[..., i][ok] for k, i in Q.items()}
    d["op_high"] = model.chance_below(x["op"][at], q)[ok]                        # chance that outturn ends below the operator's number
    d["op_big"] = (1 - model.chance_below(x["op"][at] + big, q) + model.chance_below(x["op"][at] - big, q))[ok]
    return pd.DataFrame(d)


def keep(df, issue, version):
    """Append forecasts not already in the book."""
    BOOK.mkdir(parents=True, exist_ok=True)
    df = df[df.p.notna() & df.op.notna()].assign(issue=issue, version=version, made=pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%MZ"))
    df["t"] = pd.to_datetime(df.t, utc=True).dt.strftime("%Y-%m-%dT%H:%MZ")
    for month, g in df.groupby(df.t.str[:7]):
        f = BOOK / f"{month}.csv"
        old = pd.read_csv(f) if f.exists() else None
        g = g[["made", "issue", "t", "target", "op", "p", "q10", "q90", "miss", "conf", "version"]].round({"op": 0, "p": 0, "q10": 0, "q90": 0, "miss": 0, "conf": 0})
        if old is not None:
            old["version"] = old.get("version", pd.Series(1, old.index)).fillna(1).astype(int)
            seen = set(zip(old.version, old.issue.astype(str), old.t, old.target))
            g = g[[k not in seen for k in zip(g.version, g.issue.astype(str), g.t, g.target)]]
            g = pd.concat([old, g])
        g.to_csv(f, index=False)


def live_score(h):
    f = sorted(BOOK.glob("*.csv"))
    if not f:
        return []
    b = pd.concat([pd.read_csv(x) for x in f])
    b["t"] = pd.to_datetime(b.t, utc=True)
    y = pd.DataFrame({"wind": h.wind, "solar": h.solar, "demand": h.demand, "residual": h.demand - h.wind}).stack().rename("y")
    y.index.names = ["t", "target"]
    b = b.join(y, on=["t", "target"]).dropna(subset=["y"])
    b = b[(b.target != "solar") | (b.op > 0)]
    b["version"] = b.get("version", pd.Series(1, b.index)).fillna(1).astype(int)
    return [{"version": int(v), "issue": str(i), "target": n, "hours": len(g), "mae": round((g.p - g.y).abs().mean()), "op_mae": round((g.op - g.y).abs().mean()),
             "in80": round(float(((g.y >= g.q10) & (g.y <= g.q90)).mean()), 3), "since": f"{g.t.min():%Y-%m-%d}"} for (v, i, n), g in b.groupby(["version", "issue", "target"]) if len(g) >= 24]


def fetch(version, first):
    """New runs of every weather model. A model that cannot be read is left out until it can."""
    for m in weather.STORES:
        weather.download(m, first - pd.Timedelta(days=7), workers=3)
    if version == 2:
        for m in detail.STORES:
            detail.download(m, first - pd.Timedelta(days=3), workers=4, hours=(0,))
        ukv.download(first - pd.Timedelta(days=3), workers=8)
        units.update_declared(first)


def main(version=1):
    warnings.filterwarnings("ignore")
    now = pd.Timestamp.now(tz="UTC")
    today = now.tz_convert(UK).tz_localize(None).normalize()
    first = today - pd.Timedelta(days=WINDOW)
    fetch(version, first)
    h = market.update(str((first - pd.Timedelta(days=9)).date()))
    fr = study.Frame(first, today + pd.Timedelta(days=1))
    h = fr.h
    run_day = pd.Timestamp(now.date())
    folder, names = (detail.OUT, detail.STORES) if version == 2 else (weather.RAW, weather.STORES)
    settings = model.SET2 if version == 2 else model.SET
    out = {"version": version, "made": now.strftime("%Y-%m-%dT%H:%MZ"), "runs": {m: max(p.stem[:10] for p in (folder / m).glob("????-??-??T00.npz")) for m in names}}
    if version == 2:
        out["runs"]["ukv"] = max(p.stem[:10] for p in ukv.OUT.glob("????-??-??T03.npz"))
    tomorrow = [today + pd.Timedelta(days=1)]

    # day-ahead forecast for tomorrow: the auction version, then the version with the newest ECMWF run
    parts, runs = [], {}
    fresh = have("ens", run_day, version)
    if version == 2:
        inputs = lambda k: study2.features(fr.days, k)
    else:
        inputs = lambda k: study.features(fr, k, cache=False) if k != "today" else {m: weather.features(m, fr.days, -1) for m in weather.STORES}
    am_feats, noon_feats = inputs(9), inputs(12)
    runs[9] = model.run(fr.days, fr.ok, fr.col, am_feats, 9, settings)                    # before this morning's runs are out it still has yesterday's ECMWF run
    if have("gefs", run_day, version):
        am = pd.concat([rows(fr, runs[9], n, tomorrow) for n in TARGETS])
        if now.tz_convert(UK).hour * 60 + now.tz_convert(UK).minute < 9 * 60 + 50:          # only a forecast made before the auction closed counts
            keep(am, "auction", version)
    noon = runs[12] = model.run(fr.days, fr.ok, fr.col, noon_feats, 12, settings)
    best = 12 if fresh else 9
    if fresh:
        keep(pd.concat([rows(fr, noon, n, tomorrow) for n in TARGETS]), "noon", version)
    out["day_ahead_from"] = "12:00 inputs" if best == 12 else "09:00 inputs"

    # today: blend of this morning's runs once they are out, then the within-day correction for the next 12 hours
    ready = have("gefs", run_day, version) and fresh
    feats = inputs("today")
    tod = model.run(fr.days, fr.ok, fr.col, feats, 12, settings)
    S = lambda o: {n: nowcast.series(o[n], "p", fr.idx, fr.ok) for n in ("wind", "demand", "solar")}
    t_all = h[(h.index >= pd.Timestamp(first, tz="UTC")) & (h.index < pd.Timestamp(today, tz="UTC") + pd.Timedelta(days=2))]
    nc = nowcast.run(t_all, S(noon), S(tod), leads=tuple(range(2, 13)), **(dict(declared=units.declared(), regions=np.array(REGION)) if version == 2 else {}))
    if version == 2:
        import quick
        quick.save(t_all, S(noon), S(tod), nc[2])
    base = tod if ready else noon
    parts += [rows(fr, base, n, [today - pd.Timedelta(days=k) for k in (2, 1, 0)]) for n in TARGETS]
    parts += [rows(fr, runs[best], n, tomorrow) for n in TARGETS]
    df = pd.concat(parts)
    df["t"] = pd.to_datetime(df.t, utc=True)
    df["source"] = np.where(df.t >= pd.Timestamp(tomorrow[0]).tz_localize(UK), "day-ahead", "today" if ready else "yesterday")
    df = df.set_index(["target", "t"])
    top, first_two = now.floor("h"), []
    for k, v in nc.items():
        for back in (0, 1):                                                    # the last full hour of outturn may not be published yet
            t = top + (k - back) * nowcast.H
            i = t_all.index.get_loc(t) if t in t_all.index else None
            if i is None or t < now or not np.isfinite(v["wind"]["p"][i]) or not np.isfinite(v["residual"]["q"][i]).all():
                continue
            for n in ("wind", "demand", "residual"):
                x = v[n]
                r = {"op": x["op"][i], "p": x["p"][i], "miss": x["miss"][i], **{c: x["q"][i, j] for c, j in Q.items()}, "source": "within-day"}
                q, big = x["q"][i][None], BIG[n]
                r["op_high"] = model.chance_below(np.array([x["op"][i]]), q)[0]
                r["op_big"] = 1 - model.chance_below(np.array([x["op"][i] + big]), q)[0] + model.chance_below(np.array([x["op"][i] - big]), q)[0]
                m = x["miss"][max(0, i - 24 * 365):i]
                r["conf"] = 100 * (1 - np.nanmean(m[np.isfinite(m)] < x["miss"][i]))
                if (n, t) in df.index and df.at[(n, t), "source"] != "within-day":
                    for c, val in r.items():
                        df.at[(n, t), c] = val
                if k == 2:
                    first_two.append({"t": t, "target": n, **r})
            break
    if first_two:
        keep(pd.DataFrame(first_two), "2h", version)

    y = {"wind": h.wind, "solar": h.solar, "demand": h.demand, "residual": h.demand - h.wind}
    out["targets"] = {}
    for n in TARGETS:
        d = df.loc[n].sort_index()
        d["actual"] = y[n].reindex(d.index)
        num = {c: [None if not np.isfinite(v) else int(round(v)) for v in d[c].astype(float)] for c in ("op", "p", "miss", "conf", *Q, "actual")}
        num |= {c: [None if not np.isfinite(v) else round(float(v), 3) for v in d[c].astype(float)] for c in ("op_high", "op_big")}
        out["targets"][n] = {"t": [f"{t:%Y-%m-%dT%H:%MZ}" for t in d.index], "source": list(d.source), "big": BIG[n], **num}

    # expected output and its spread at each site, today and tomorrow, for the map
    from sites import WIND
    sites = [(n, v[:2]) for n, v in FARMS.items()] if version == 2 else list(WIND.items())
    pick = [(feats["ens"] if ready else noon_feats["ens"], -2), (noon_feats["ens"] if fresh else am_feats["ens"], -1)]
    if all(np.isfinite(f["pw"][i]).any() for f, i in pick):
        t = pd.DatetimeIndex(np.concatenate([fr.idx.values.reshape(fr.ok.shape)[i][fr.ok[i]] for _, i in pick]))
        mean, sd = (np.concatenate([g(f["pw"][i][:, fr.ok[i]], 0) for f, i in pick]) for g in (np.nanmean, np.nanstd))
        w = np.mean([noon["wind"]["sites"][m][-1] for m in noon["wind"]["sites"] if np.isfinite(noon["wind"]["sites"][m][-1]).all()], 0)
        out["map"] = {"t": [f"{x:%Y-%m-%dT%H:%MZ}" for x in t], "sites": [{"name": n, "lat": a, "lon": b, "w": round(float(w[j]), 4), "p": (mean[:, j] * 100).round().astype(int).tolist(),
                                                                            "sd": (sd[:, j] * 100).round().astype(int).tolist()} for j, (n, (a, b)) in enumerate(sites)]}

    # wind for the following days, from the two ensembles at 27 sites in both versions
    out["week"] = []
    if have("gefs", run_day):
        for a in range(0, 5):
            f2 = study.Frame(first + pd.Timedelta(days=a + 1), today + pd.Timedelta(days=a + 1))
            f2.h = h.reindex(pd.date_range(h.index[0], h.index[-1] + pd.Timedelta(days=8), freq="h"))
            f2.h["wind_cap"] = f2.h.wind_cap.ffill()
            nan = lambda n, f2=f2: np.full(f2.ok.shape, np.nan) if n.startswith("wind_op") else f2.col(n)
            o = model.run(f2.days, f2.ok, nan, {"gefs": weather.features("gefs", f2.days, a), "ens": weather.features("ens", f2.days, a + 1)}, 9, full=False)["wind"]
            ok = f2.ok[-1]
            out["week"].append({"day": f"{f2.days[-1]:%Y-%m-%d}", **{c: [int(v) if np.isfinite(v) else None for v in o["q"][-1][ok][:, j]] for c, j in (("q10", 1), ("q50", 9), ("q90", 17))},
                                "conf": round(float(np.nanmean(o["conf"][-1][ok]))), "cap": int(f2.col("wind_cap")[-1, 0])})

    # how the blend is weighted now, and scores of the last 30 finished days on the same as-issued basis
    out["weights"] = {n: {m: None if not np.isfinite(w) else round(float(w), 3) for m, w in zip([*noon[n]["names"], "constant"], noon[n]["weights"][np.isfinite(noon[n]["weights"][:, 1:-1]).any(1)][-1])} for n in ("wind", "solar")}
    out["stretch"] = {n: round(float(noon[n]["stretch"][-1]), 3) for n in TARGETS}
    last30 = fr.ok & ((fr.days >= today - pd.Timedelta(days=31)) & (fr.days < today - pd.Timedelta(days=0)))[:, None]
    out["recent"] = {}
    for n in TARGETS:
        s = study.score(noon[n], last30)
        out["recent"][n] = {k: s[k] for k in ("hours", "mae", "op_mae", "cut", "cover")}
    out["live"] = live_score(h)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "latest.json").write_text(json.dumps(out, separators=(",", ":")))
    print(json.dumps({k: out[k] for k in ("made", "runs", "day_ahead_from", "weights", "recent", "live")}, indent=1))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
