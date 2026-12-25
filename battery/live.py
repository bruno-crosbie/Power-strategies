"""Daily run. Settles finished delivery days, then plans tomorrow before its auction. Paper operation only.

  python fetch.py market frequency && python live.py

State and results are kept in docs/battery/data/live.json, which is also the data file of the "Daily run" tab.
  plan     made for tomorrow from data public by 09:00 UK today. A plan is remade until 09:50 UK and then left alone.
           A plan first made after 09:50 is marked late.
  settle   each finished day is run once through the same three decision stages as the backtest, starting from the charge left by
           the day before, with the price forecast that was stored in its plan.
Balancing mechanism income is left out because the regional acceptance rates need the full fleet download.
"""
import json

import numpy as np
import pandas as pd

import core as C
import forecast
from backtest import POLICIES, Battery, Policy, choose, day_plan, inputs
from export import OUT, r
from fetch import TZ, efa_day, load

FILE = OUT / "live.json"
START = pd.Timestamp("2026-12-26")        # first day planned in advance
WARM = 5                                  # days run before START so that the first charge level is realistic
B, POL = Battery(), Policy()


def label(m):
    return " + ".join(f"{p} {x:.0%}" for p, x in zip(C.PRODUCTS, C.MENU[m]) if x) or "none"


def finished(D, today):
    """All prices and frequency published; gaps are accepted once the day is four days old."""
    if D >= today:
        return False
    t = pd.Series(pd.date_range((D - pd.Timedelta(hours=1)).tz_localize(TZ), (D + pd.Timedelta(hours=23)).tz_localize(TZ), freq="30min", inclusive="left"))
    full = all(t.dt.tz_convert("UTC").isin(load(k).t).all() for k in ("mid", "freq"))
    return full or today - D > pd.Timedelta(days=4)


def settle(state, today):
    days = inputs()[0]
    D = pd.Timestamp(state["ledger"][-1]["day"]) + pd.Timedelta(days=1) if state["ledger"] else START
    c = state.get("charge")
    if c is None:                          # first use: replay the days before START
        c = {"model": [0, 0, 0], "perfect": [0, 0, 0]}
        for d in pd.date_range(START - pd.Timedelta(days=WARM), START - pd.Timedelta(days=1)):
            if d not in days or not finished(d, today):
                return
            for k in c:
                x = day_plan(d, B, POLICIES[k], *c[k])
                c[k] = [float(x["soc"][-1]), *x["ends"]]
    while D in days and finished(D, today):
        g, plan = days[D], state["plans"].get(f"{D:%Y-%m-%d}")
        if plan:
            g["da_fc"] = np.repeat(plan["fc"], 2)[:len(g)]
        x, y = day_plan(D, B, POL, *c["model"]), day_plan(D, B, POLICIES["perfect"], *c["perfect"])
        c = {k: [float(v["soc"][-1]), *v["ends"]] for k, v in (("model", x), ("perfect", y))}
        e = x["eac"].sum(0)
        row = {"da": x["da_gbp"].sum(), "id": x["id_gbp"].sum(), "response": e[:6].sum(), "reserve": e[6:].sum()}
        row["total"] = sum(row.values())
        row["perfect"] = y["da_gbp"].sum() + y["id_gbp"].sum() + y["eac"].sum()
        row["mae"] = np.abs(g.da_fc - g.da).mean()
        state["ledger"].append({"day": f"{D:%Y-%m-%d}", "status": "missed" if not plan else "late" if plan["late"] else "planned",
                                **{k: round(float(v), 2) for k, v in row.items()}})
        D += pd.Timedelta(days=1)
    state["charge"] = c


def expected_charge(state, today):
    """Charge at the end of today as expected at 09:00, from the days since the last settled one."""
    days = inputs()[0]
    c = (state.get("charge") or {}).get("model") or [0, 0, 0]
    D = pd.Timestamp(state["ledger"][-1]["day"]) + pd.Timedelta(days=1) if state["ledger"] else START
    while D <= today and D in days:
        x = day_plan(D, B, POL, *c)
        c = [float(x["soc"][-1]), *x["ends"]]
        D += pd.Timedelta(days=1)
    return c[1]


def plan(state, now):
    D = pd.Timestamp(now.date()) + pd.Timedelta(days=1)
    key, late = f"{D:%Y-%m-%d}", now.hour * 60 + now.minute > 9 * 60 + 50
    old = state["plans"].get(key)
    if D < START or (old and late):
        return
    p = pd.read_parquet(forecast.DATA / "pred_da.parquet")
    p = p[efa_day(p.t) == D].sort_values("t")
    if len(p) < 23 or p.da_fc.isna().any():
        print("forecast inputs for", key, "are not published yet")
        return
    _, daily, cube, _, _ = inputs()
    fc = np.repeat(p.da_fc.values, 2)
    loc = p.t.dt.tz_convert(TZ)
    blk = np.repeat((((loc.dt.hour + 1) % 24) // 4).values, 2).astype(np.int64)
    u = daily.iloc[-1].values
    drift = np.tile(np.concatenate([np.where(np.arange(6) % 2 == 0, -u / B.eta, u * B.eta) * .5, np.zeros(6)]) @ C.MENU.T, (len(fc), 1)) * B.P
    c = cube["am", "fc"]
    price = np.nan_to_num(c.loc[D].values.reshape(6, 12).astype(float)) if D in c.index else np.zeros((6, 12))
    rev = (price @ C.MENU.T) * (np.bincount(blk, minlength=6) / 2)[:, None] * B.P
    z, lam, mt, s0 = np.zeros(len(fc)), float(np.sort(fc)[:8].mean()), (C.M_LOW, C.M_HIGH, *C.bounds(B.P, B.E, B.eta)), expected_charge(state, D - pd.Timedelta(days=1))
    _, _, pick = C.plan(fc, z, blk, 6, rev, drift, 0.0, B.P, B.E, B.eta, B.wear, lam, *mt, C.feasible(B.P, B.E, B.eta))
    sel = choose(pick, fc, z, blk, drift, 0.0, B, lam, s0)
    net, _ = C.follow(fc, z, blk, 6, sel, drift, 0.0, B.P, B.E, B.eta, B.wear, lam, *mt, s0)
    q = np.repeat(net.reshape(-1, 2).mean(1), 2)
    hm = lambda k: f"{(23 + 4 * k) % 24:02d}:00"
    state["plans"][key] = {"day": key, "made": int(now.timestamp() * 1000), "late": late, "fc": r(p.da_fc.values), "q": r(q, 3),
                           "blocks": [{"from": hm(k), "to": hm(k + 1), "name": label(sel[k]), "gbp": round(float(rev[k, sel[k]]), 1)} for k in range(6)]}


def main():
    now = pd.Timestamp.now(tz=TZ)
    today = pd.Timestamp((now + pd.Timedelta(hours=1)).date())
    first = (now.tz_localize(None).normalize().replace(day=1) - pd.DateOffset(months=1))
    forecast.run(f"{first:%Y-%m-%d}")
    inputs.cache_clear()
    state = json.loads(FILE.read_text()) if FILE.exists() else {"start": f"{START:%Y-%m-%d}", "plans": {}, "ledger": []}
    settle(state, today)
    plan(state, now)
    done = {x["day"] for x in state["ledger"]}
    state["plans"] = {k: v for k, v in sorted(state["plans"].items()) if k not in done}
    state["updated"] = int(now.timestamp() * 1000)
    state["plan"] = state["plans"][max(state["plans"])] if state["plans"] else None
    FILE.write_text(json.dumps(state, separators=(",", ":"), allow_nan=False))
    print(f"{len(state['ledger'])} days settled, plan for {state['plan'] and state['plan']['day']}")


if __name__ == "__main__":
    main()
