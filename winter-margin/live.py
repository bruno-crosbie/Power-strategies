"""Daily forecast of the next 14 days with the models of the study.

  python live.py fit       fit on every winter so far and store live/fit.pkl (needs the study data)
  python live.py run       download the last weeks, forecast, append the record in results/live, write docs/winter/data/latest.json

Run at about 12:15 UTC. It keeps no state except the fit and the record, so a missed day needs no repair. From April to September it does nothing.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIVE = HERE / "live"
if __name__ == "__main__" and sys.argv[1] == "run":
    os.environ.setdefault("WINTER_DATA", str(LIVE / "data"))

import numpy as np
import pandas as pd

import fetch as F
import weather as W
from forecast import *
from truth import BATTERY, build, notices

BACK = 36
PAGE = HERE.parent / "docs" / "winter" / "data"
QS = (10, 25, 50, 75, 90)


def fit_all():
    import score as S
    days, o, y, w0, cap, table, share, week = prepare()
    good = np.isfinite(o["windpot"]).all(1) & np.isfinite(w0["temp"]).all((1, 2)) & np.isfinite(w0["tmean"]).all(1) & np.isfinite(y)
    m = fit(days, o, w0, cap, share, week, np.where(good)[0], table)
    for k in ("wind", "demand", "imports"):
        m[k].res = m[k].res.astype("f4")
    x = pd.read_parquet(OUT / "scored.parquet")
    sims, _ = S.sims()
    sims["g"] = sims.lead.map(S.GROUP)
    cal = {}
    for g, t in sims[sims.y.notna()].groupby("g"):
        e = t.y - t.med
        cal[g] = (float(e.mean()), float(np.sqrt(((e - e.mean()) ** 2).mean() / (t.sd ** 2).mean())))
    # chance of a very tight day: the test found it too high, so it is corrected by a logistic curve fitted on all scored winters
    from sklearn.linear_model import LogisticRegression
    t = x[(x.w >= 2023) & x.y.notna()]
    lo = np.log(t.very / (1 - t.very))
    c = LogisticRegression(C=1e6).fit(lo.values[:, None], t.y < 2500)
    LIVE.mkdir(exist_ok=True)
    pickle.dump({"parts": m, "cal": cal, "very": (float(c.intercept_[0]), float(c.coef_[0, 0])), "cap": float(cap[-1]), "until": f"{days[good].max():%F}"}, open(LIVE / "fit.pkl", "wb"))
    print("fit to", days[good].max().date(), cal, "very", c.intercept_, c.coef_, round((LIVE / "fit.pkl").stat().st_size / 1e6, 1), "MB")


def limits_by_unit(first):
    """Declared limits of all units over the last weeks, in the shape that the unit panel has."""
    u = pd.read_csv(UNITS).set_index("u")
    us, last = list(u.index), F.today()
    jobs = [(a, us[i:i + 25]) for a in pd.date_range(first, last, freq="4D") for i in range(0, len(us), 25)]

    def one(j):
        a, q = j
        r = F.get(f"{F.ELEXON}/datasets/MELS/stream", [("from", f"{a:%F}T00:00Z"), ("to", f"{min(a + 3 * D, last):%F}T23:30Z")] + [("bmUnit", x) for x in q]).json()
        x = pd.DataFrame(r)
        if x.empty:
            return None
        w = (pd.to_datetime(x.timeTo) - pd.to_datetime(x.timeFrom)).dt.total_seconds().clip(lower=0)
        g = pd.DataFrame({"u": x.bmUnit, "d": x.settlementDate, "sp": x.settlementPeriod, "x": (x.levelFrom + x.levelTo) / 2 * w, "w": w}).groupby(["u", "d", "sp"]).sum()
        g = g[g.w > 0]
        return (g.x / g.w).rename("mel").reset_index()
    with ThreadPoolExecutor(10) as ex:
        p = pd.concat([x for x in ex.map(one, jobs) if x is not None]).drop_duplicates(["u", "d", "sp"])
    p["kind"] = p.u.map(u.kind)
    g = p.groupby(["d", "sp", "kind"]).agg(mel=("mel", "sum"), n=("mel", "count")).unstack()
    g.columns = [f"{a}_{b}" for a, b in g.columns]
    for k in STATIONS + ["PS", "BATTERY"]:
        for a in ("mel", "n"):
            if f"{a}_{k}" not in g:
                g[f"{a}_{k}"] = 0.
    g = g.fillna(0).reset_index()
    g["t"] = pd.to_datetime(g.d).dt.tz_localize(UK).dt.tz_convert("UTC") + pd.to_timedelta((g.sp.astype(int) - 1) * 30, unit="m")
    q = p[p.sp.between(33, 40)].groupby(["d", "u"]).mel.min().to_frame("mel")
    q = q.join(p[p.sp.between(17, 22)].groupby(["d", "u"]).mel.min().rename("morning"), how="outer").reset_index()
    q["d"] = pd.to_datetime(q.d)
    OUT.mkdir(parents=True, exist_ok=True)
    q.to_parquet(OUT / "unit_peak.parquet")
    return g.set_index("t").drop(columns=["d", "sp"]).sort_index()


def download(issue):
    first = f"{issue - BACK * D:%F}"
    names = ["lolp", "warnings", "surplus", "ndfd", "units", "fuel", "windfor", "demand"]
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda n: F.update(n, first, every=True), names))
    F.update("limits"), F.update("curtailed", first)
    W.ens(first, every=True, workers=6)


def gas_short():
    """MW of gas-fired plant without gas, by day: a slot for the gas balance model. Empty file or no file means none."""
    f = HERE / "inputs" / "gas_shortage.csv"
    return pd.read_csv(f, parse_dates=["date"]).set_index("date").mw if f.exists() else pd.Series(dtype=float)


def run():
    now = pd.Timestamp.now("UTC").tz_localize(None)
    issue = now.normalize()
    if issue.month in (4, 5, 6, 7, 8, 9):
        return print("outside October to March: nothing to do")
    if "--keep" not in sys.argv:
        download(issue)
    build(limits_by_unit(issue - BACK * D))
    fitd = pickle.load(open(LIVE / "fit.pkl", "rb"))
    days = pd.date_range(issue - BACK * D, issue + 14 * D)
    with ProcessPoolExecutor(2) as ex:
        list(ex.map(grid_one, [0], [days]))
        list(ex.map(grid_one, range(1, 15), [days[days == issue + L * D] for L in range(1, 15)]))
    days, o, y, w0, cap, table, share, week = prepare(days)
    cap = np.maximum(fitd["cap"], cap)
    view, m, rng, gas = operator_views(days, o), fitd["parts"], np.random.default_rng(int(f"{issue:%Y%m%d}")), gas_short()
    group = {L: (0 if L <= 2 else 1 if L <= 4 else 2 if L <= 7 else 3 if L <= 10 else 4) for L in range(1, 15)}
    from score import chance
    q = pd.read_parquet(RAW / "surplus.parquet")
    surplus = q[(q.day == issue) & (q.what == "surplus")].set_index("date").mw
    out, stamp = [], f"{now:%Y-%m-%dT%H:%MZ}"
    for L in LEADS:
        d = issue + L * D
        sel = np.where(days == d)[0]
        s, p = simulate(L, days, sel, m, o, w0, cap, share, table, rng, sims=20, keep=True, view=view)
        if not np.isfinite(s).all():
            print("no forecast for", d.date())
            continue
        s, p = s[0] - gas.get(d, 0.), p[0]
        a, k = fitd["cal"][group[L]]
        med = np.median(s, 0)
        low = s.min(1)
        lm = np.median(low)
        Z = (low - lm) * k + lm + a
        H = (s - med) * k + med + a                                           # hourly, same correction
        v = chance(Z[None], 2500.)[0]
        v = 1 / (1 + np.exp(-(fitd["very"][0] + fitd["very"][1] * np.log(v / (1 - v)))))
        # shortage: batteries at full power with 1.7 hours of energy, under two views of the cables
        bat = float(np.nanmean(p["battery"])) / BATTERY
        e = H - BATTERY * bat + np.clip(-p["imports"], 0, None)
        fixv = lambda q: float(1 / (1 + np.exp(-(fitd["very"][0] + fitd["very"][1] * np.log(max(q, 1e-6) / (1 - min(q, .999)))))))      # the tail correction of the very tight days
        short = fixv(lack(e, bat))                                                  # cables follow the market, exports stopped
        safe = fixv(lack(H - BATTERY * bat + np.clip(6600 - p["imports"], 0, None), bat))  # cables bring the 6.6 GW the operator counts on
        at = int(HOURS[np.bincount(s.argmin(1), minlength=16).argmax()])
        i = at - HOURS[0]
        c = lambda q: round(float(np.mean(q[:, i] if np.ndim(q) == 2 else (q[i] if np.size(q) == 16 else np.mean(q)))))
        out.append(dict(date=f"{d:%F}", lead=int(L), published=stamp, tight=round(t5 := float(chance(Z[None], 5000.)[0]), 4), very=round(min(float(v), t5), 4), short=round(short, 4), short_cables=round(safe, 4), operator=None if not np.isfinite(op_s := surplus.get(d, np.nan)) else round(float(op_s)),
                        **{f"q{q}": round(float(np.quantile(Z, q / 100))) for q in QS}, hour=at,
                        parts={"stations": c(p["stations"]), "wind": c(p["wind"]), "imports": c(p["imports"]), "hydro": c(p["hydro"]), "battery": c(p["battery"]), "demand": c(p["demand"]), "locked": c(p["off"])},
                        hours={"q10": np.quantile(H, .1, 0).round().astype(int).tolist(), "q50": np.quantile(H, .5, 0).round().astype(int).tolist(), "q90": np.quantile(H, .9, 0).round().astype(int).tolist(),
                               "tight": (H < 5000).mean(0).round(3).tolist()}, gas_short_mw=float(gas.get(d, 0.))))
    record(out, issue, y, days)
    e = notices() if (RAW / "warnings.parquet").exists() else pd.DataFrame()
    e = e[~e.cancelled & (e.day >= issue - BACK * D)] if len(e) else e
    j = {"published": stamp, "issue": f"{issue:%F}", "fit_until": fitd["until"], "hours": HOURS.tolist(), "days": out,
         "past": [dict(date=f"{d:%F}", low=None if np.isnan(v) else round(float(v))) for d, v in zip(days, y) if d < issue],
         "notices": [dict(day=f"{r.day:%F}", start=r.start, end=r.end, short=r.shortfall, excluded=r.excluded) for r in e.itertuples()] if len(e) else [],
         "record": summary()}
    PAGE.mkdir(parents=True, exist_ok=True)
    (PAGE / "latest.json").write_text(json.dumps(j, separators=(",", ":"), default=float))
    print(stamp, *[f"{q['date']} {q['tight']:.0%}/{q['very']:.0%} {q['q50']:,}" for q in out], sep="\n")


def lack(e, bat, hours=1.7):
    """Share of simulations with an hour that batteries of limited energy cannot cover."""
    used = np.minimum(np.clip(-e, 0, None), bat)
    left = np.clip(hours * bat - np.cumsum(used, 1) + used, 0, None)
    return float(((np.clip(-e, 0, None) - np.minimum(used, left)) > 0).any(1).mean())


def record(out, issue, y, days):
    """One line per forecast and per forecast hour, each with its publication time. A forecast is never changed; the real margin is added when it is known."""
    d = HERE / "results" / "live"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "forecasts.csv"
    new = pd.DataFrame([{"issue": f"{issue:%F}", **{k: v for k, v in q.items() if k not in ("parts", "hours")}, **q["parts"]} for q in out])
    old = pd.read_csv(f) if f.exists() else None
    if old is None or f"{issue:%F}" not in set(old.issue):
        pd.concat([old, new]).to_csv(f, index=False)
        h = pd.DataFrame([dict(issue=f"{issue:%F}", published=q["published"], date=q["date"], hour=int(k), q10=q["hours"]["q10"][i], q50=q["hours"]["q50"][i], q90=q["hours"]["q90"][i], tight=q["hours"]["tight"][i])
                          for q in out for i, k in enumerate(HOURS)])
        g = d / f"hourly-{issue:%Y-%m}.csv"
        h.to_csv(g, mode="a", header=not g.exists(), index=False)
    # half-hourly margins of the past days
    t = pd.read_parquet(OUT / "truth.parquet")
    t = t[(t.day < issue)].dropna(subset=["spare"])
    t = pd.DataFrame({"start": t.index.strftime("%Y-%m-%dT%H:%MZ"), "spare_mw": t.spare.round().astype(int), "operator_margin_mw": t.drm.round(), "computed": f"{pd.Timestamp.now('UTC'):%Y-%m-%dT%H:%MZ}"})
    g = d / "outturn.csv"
    o = pd.read_csv(g) if g.exists() else None
    if o is not None:
        t = pd.concat([o, t[~t.start.isin(o.start)]])
    t.sort_values("start").to_csv(g, index=False)


def summary():
    d = HERE / "results" / "live"
    f, o = pd.read_csv(d / "forecasts.csv"), pd.read_csv(d / "outturn.csv")
    t = pd.to_datetime(o.start, utc=True).dt.tz_convert(UK)
    o = o[(t.dt.hour >= 6) & (t.dt.hour < 22)].assign(date=t.dt.strftime("%Y-%m-%d"))
    g = o.groupby("date").spare_mw.agg(["min", "count"])
    f["y"] = f.date.map(g["min"][g["count"] >= 26])
    q = f[f.y.notna()]
    r = {"first": f.issue.min(), "issues": int(f.issue.nunique()), "scored": len(q)}
    if len(q):
        hit = (q.y < 5000).astype(float)
        r.update(brier=round(float(((q.tight - hit) ** 2).mean()), 4), miss=round(float((q.q50 - q.y).abs().mean())), inside=round(float(((q.y >= q.q10) & (q.y <= q.q90)).mean()), 3), tight_days=int((q.drop_duplicates("date").y < 5000).sum()))
        r["last"] = [dict(date=a.date, lead=int(a.lead), tight=a.tight, q10=int(a.q10), q50=int(a.q50), q90=int(a.q90), y=int(a.y)) for a in q[q.lead <= 3].sort_values(["date", "lead"]).tail(30).itertuples()]
    return r


if __name__ == "__main__":
    {"fit": fit_all, "run": run}[sys.argv[1]]()
