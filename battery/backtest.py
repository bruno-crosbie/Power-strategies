"""Backtest of the battery optimiser with the real order of decisions.

  09:00 D-1  forecast day-ahead and ancillary prices, plan the day, sell/buy the plan in the 09:50 day-ahead auction
  14:00 D-1  day-ahead result known. Offer one basket per 4-hour block (or several mutually exclusive ones) into the
             NESO auction, each priced at its opportunity cost: the wholesale value given up by holding it
  on D       before every half-hour: update the intraday price forecast, re-plan the rest of the day, trade the difference
             between the new schedule and the position already sold; receive balancing acceptances at the location's rate

Prices are taken as given (1 MW battery). Everything a decision uses was public at that time.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from functools import lru_cache

import numpy as np
import pandas as pd

import core as C
from fetch import DATA, efa_day, load

SPLIT = {"train": ("2024-10-01", "2025-06-30"), "validation": ("2025-07-01", "2025-12-31"), "test": ("2026-01-01", "2026-12-23")}


@dataclass(frozen=True)
class Battery:
    P: float = 1.0
    E: float = 2.0
    eta: float = .93            # one way; 86.5% round trip
    wear: float = 10.0          # £/MWh discharged: hurdle for cell wear used in every decision, not deducted from revenue
    id_cost: float = 1.5        # £/MWh paid on every intraday trade (half bid-offer spread and fees)


@dataclass(frozen=True)
class Policy:
    da: str = "model"           # model | yesterday | perfect | none | fixed
    eac: str = "model"          # model | yesterday | perfect | none | dc (always DC low and high)
    intraday: bool = True
    hurdle: float = 8.0         # £/MWh the forecast gain must exceed before an intraday trade (the true cost is Battery.id_cost)
    shrink: float = 1.0         # share of the fitted persistence of intraday surprises that is believed
    foresight: bool = False     # intraday prices known in advance (upper bound only)
    region: str | None = None   # balancing acceptances of this region
    bids: bool = True           # offer all baskets at opportunity cost; False: only the basket chosen from the forecast
    reserve: bool = True


@lru_cache(1)
def inputs():
    """Per-day arrays, assembled once."""
    da = load("da")
    hh = pd.concat([da, da.assign(t=da.t + pd.Timedelta(minutes=30))]).sort_values("t")
    hh["day"] = efa_day(hh.t)
    pid = pd.read_parquet(DATA / "pred_id.parquet")[["t", "basis_fc"]]
    pda = pd.read_parquet(DATA / "pred_da.parquet")[["t", "da_fc", "da_l1"]]
    hh = hh.merge(load("mid")[["t", "mid"]], on="t", how="left").merge(pid, on="t", how="left").merge(load("freq"), on="t", how="left")
    hh["hr"] = hh.t.dt.floor("h")
    hh = hh.merge(pda.rename(columns={"t": "hr"}), on="hr", how="left")
    hh[["da_fc", "da_l1"]] = hh[["da_fc", "da_l1"]].ffill(limit=4)
    fr = [p for p in C.RESPONSE]
    hh[fr] = hh[fr].fillna(hh[fr].mean())
    err = (hh.mid - hh.da - hh.basis_fc).clip(-100, 100)
    hh["recent"] = err.rolling(4, min_periods=1).mean().shift(3).fillna(0.0)
    hh["real"] = hh.mid.fillna(hh.da + hh.basis_fc)
    loc = hh.t.dt.tz_convert("Europe/London")
    hh["blk"] = ((loc.dt.hour + 1) % 24) // 4
    daily = hh.groupby("day")[fr].mean().rolling(28, min_periods=5).mean().shift(2)
    an = pd.read_parquet(DATA / "pred_an.parquet")
    cube = {}
    for (stage), g in an.groupby("stage"):
        for col in ("price", "fc", "l1"):
            p = g.pivot_table(index="day", columns=["blk", "product"], values=col)
            p = p.reindex(columns=pd.MultiIndex.from_product([range(6), C.PRODUCTS]))
            cube[stage, col] = p
    carry = json.loads((DATA / "carry.json").read_text())
    acc = pd.read_parquet(DATA / "accept.parquet") if (DATA / "accept.parquet").exists() else None
    acc = {} if acc is None else {r: g.set_index("t")[["of", "op", "bf", "bp"]] for r, g in acc.groupby("region")}
    out = {}
    for d, g in hh.groupby("day"):
        if d < pd.Timestamp("2024-10-01") or g.basis_fc.isna().any() or g.da_fc.isna().any() or len(g) < 46:
            continue
        out[d] = g.reset_index(drop=True)
    return out, daily, cube, carry, acc


def _drift(u, eta):
    """MWh change of stored energy per half-hour for each basket and MW, from delivery shares u[t, response product]."""
    full = np.zeros((len(u), 12))
    full[:, :6] = np.where(np.arange(6) % 2 == 0, -u / eta, u * eta) * .5
    return full @ C.MENU.T


def choose(pick, price, q, blk, drift, cost, b: Battery, lam, s):
    """Basket per block, read from the plan while following the state of charge forward."""
    mt = (C.M_LOW, C.M_HIGH, *C.bounds(b.P, b.E, b.eta))
    sel = np.zeros(6, np.int64)
    for k in range(6):
        sel[k] = pick[k, min(int(round(s / b.E * (C.NS - 1))), C.NS - 1)]
        tmp = sel.copy()
        tmp[k + 1:] = sel[k]
        _, soc = C.follow(price, q, blk, 6, tmp, drift, cost, b.P, b.E, b.eta, b.wear, lam, *mt, s)
        s = soc[np.where(blk == k)[0][-1] + 1]
    return sel


def day_plan(D, b: Battery, pol: Policy, s0: float, s_am: float, s_pm: float):
    """Run the three decision stages for one delivery day. Returns a dict of half-hourly results."""
    days, daily, cube, carry, acc = inputs()
    g = days[D]
    T = len(g)
    blk = g.blk.values.astype(np.int64)
    nb = 6
    hrs = np.bincount(blk, minlength=6) / 2
    M = len(C.MENU)
    da, mid = g.da.values, g.real.values
    par = (b.P, b.E, b.eta, b.wear)
    mt = (C.M_LOW, C.M_HIGH, *C.bounds(b.P, b.E, b.eta))
    u_exp = np.tile(daily.loc[D].values, (T, 1))
    dr_exp = _drift(u_exp, b.eta) * b.P
    dr_real = _drift(g[C.RESPONSE].values, b.eta) * b.P
    z = np.zeros(T)

    def prices(stage, col):
        c = cube[stage, col]
        a = c.loc[D].values.reshape(6, 12) if D in c.index else np.full((6, 12), np.nan)
        return np.nan_to_num(a.astype(float), nan=0.0)

    real = prices("pm", "price")
    allowed = C.feasible(b.P, b.E, b.eta)
    if pol.eac == "none":
        allowed[1:] = False
    elif pol.eac == "dc":
        dc = int(np.where((C.MENU[:, 0] == 1) & (C.MENU[:, 1] == 1))[0][0])
    if not pol.reserve:
        allowed &= C.MENU[:, 6:].sum(1) == 0
    col = {"model": "fc", "yesterday": "l1", "perfect": "price"}.get(pol.eac, "fc")
    rev = lambda p: (p @ C.MENU.T) * hrs[:, None] * b.P
    rev_real = rev(real)

    # stage 1: day-ahead
    pda = {"model": g.da_fc.values, "yesterday": g.da_l1.values, "perfect": da}.get(pol.da, g.da_fc.values)
    lam = float(np.sort(pda)[:8].mean())
    path = lambda pick, price, q, cost, s: choose(pick, price, q, blk, dr_exp, cost, b, lam, s)
    if pol.da in ("none", "fixed"):
        q = z.copy()
        if pol.da == "fixed":                                # charge 02:00-04:30, discharge 17:00-19:00 UK time
            sp = np.arange(T)
            n = b.E / b.P * 2
            q[(sp >= 6) & (sp < 6 + n / b.eta)] = -b.P * min(1.0, n / b.eta / np.ceil(n / b.eta))
            q[(sp >= 36) & (sp < 36 + n)] = b.P * b.eta
    else:
        V, cont, pick = C.plan(pda, z, blk, nb, rev(prices("am", col)), dr_exp, 0.0, *par, lam, *mt, allowed)
        sel = path(pick, pda, z, 0.0, s_am)
        net, _ = C.follow(pda, z, blk, nb, sel, dr_exp, 0.0, *par, lam, *mt, s_am)
        q = np.repeat(net.reshape(-1, 2).mean(1), 2)
    lam = float(np.sort(da)[:8].mean())

    # stage 2: ancillary auction
    fc0 = mid if pol.foresight else da + g.basis_fc.values if pol.intraday else da
    V, cont, pick = C.plan(fc0, q, blk, nb, rev(prices("pm", col)), dr_exp, pol.hurdle, *par, lam, *mt, allowed)
    sel_plan = path(pick, fc0, q, pol.hurdle, s_pm)
    sel = np.zeros(nb, np.int64)
    s = s_pm
    bids = []
    _, soc_plan = C.follow(fc0, q, blk, nb, sel_plan, dr_exp, pol.hurdle, *par, lam, *mt, s_pm)
    for k in range(nb):
        s = soc_plan[np.where(blk == k)[0][0]]
        i = min(int(round(s / b.E * (C.NS - 1))), C.NS - 1)
        base = cont[k, 0, i] if allowed[0] else 0.0
        c = np.where(allowed, base - cont[k, :, i], 1e9)     # opportunity cost of each basket, £ for the block
        cand = c if pol.bids else np.where(np.arange(M) == sel_plan[k], c, 1e9)
        surplus = rev_real[k] - cand
        surplus[0] = 0.0 if allowed[0] else -1e9
        sel[k] = int(np.argmax(surplus)) if pol.eac != "none" else 0
        bids.append(c)
    if pol.eac == "dc":                                      # first block (23:00 to 03:00) is left free to restore energy
        sel[:] = [0, dc, dc, dc, dc, dc]
        lam, q = 150.0 if s0 < b.E / 2 else 0.0, z
    # stage 3: intraday and balancing
    a = acc.get(pol.region)
    if a is not None:
        a = a.reindex(g.t).fillna(0.0)
        bo = [a[k].values.astype(float) for k in ("of", "op", "bf", "bp")]
    else:
        bo = [z, z, z, z]
    if pol.intraday:
        rho = carry[max(k for k in carry if k <= f"{D:%Y-%m}" or k == min(carry))]
        lead = np.clip(np.arange(T)[None, :] - np.arange(T)[:, None], 0, 49)
        fc = fc0[None, :] + pol.shrink * np.array(rho)[lead] * g.recent.values[:, None]
        cost = pol.hurdle
        if pol.foresight:
            fc, cost = np.tile(mid, (T, 1)), b.id_cost
    else:
        fc, cost = np.tile(da, (T, 1)), 500.0                # no intraday market: any change of plan is a last resort
    net, bm, bmg, soc, short = C.run_day(fc.astype(float), mid.astype(float), q, blk, sel, dr_exp, dr_real, cost, *par, lam, *mt, s0, *bo, C.M_ELOW, C.M_EHIGH)
    # state of charge at the end of the day as expected at 09:00 and 14:00, the starting points of tomorrow's two plans
    ends = []
    for t0 in (20, 30):
        _, e = C.follow(fc[t0, t0:], q[t0:], blk[t0:], nb, sel, dr_exp[t0:], cost, *par, lam, *mt, soc[t0])
        ends.append(float(e[-1]))
    tr = net - q
    pay = (C.MENU[sel] * real).astype(float)[blk] * .5 * b.P  # £ per half-hour and product
    low = np.array([p[-1] == "L" or p[0] == "P" for p in C.PRODUCTS])
    pay[:, low] *= (1 - short[:, :1])
    pay[:, ~low] *= (1 - short[:, 1:])
    ud = (C.MENU[sel][blk][:, :6] * g[C.RESPONSE].values * .5 * b.P)
    dis = np.clip(net, 0, None) * .5 + np.clip(bm, 0, None) + ud[:, ::2].sum(1)
    return dict(q=q, net=net, bm=bm, bm_gbp=bmg, soc=soc, sel=sel, sel_plan=sel_plan, da_gbp=q * da * .5,
                id_gbp=tr * mid * .5 - np.abs(tr) * b.id_cost * .5, eac=pay, dis=dis, short=short, da=da, mid=mid, fc=fc0, pda=pda,
                blk=blk, t=g.t.values, bids=np.array(bids), prices=real, soc_plan=soc_plan, ends=ends)


def run(b: Battery = Battery(), pol: Policy = Policy(), start="2024-10-01", end="2026-12-23", keep=False):
    days = [d for d in inputs()[0] if pd.Timestamp(start) <= d <= pd.Timestamp(end)]
    s, sp = 0.0, (0.0, 0.0)
    rows, full = [], {}
    for D in days:
        r = day_plan(D, b, pol, s, *sp)
        s, sp = float(r["soc"][-1]), r["ends"]
        e = r["eac"].sum(0)
        rows.append({"day": D, "da": r["da_gbp"].sum(), "id": r["id_gbp"].sum(), "bm": r["bm_gbp"].sum(),
                     "response": e[:6].sum(), "reserve": e[6:].sum(), "cycles": r["dis"].sum() / b.E, "wear": r["dis"].sum() * b.wear,
                     "bm_out": np.clip(r["bm"], 0, None).sum(), "bm_in": -np.clip(r["bm"], None, 0).sum(),
                     "export": (np.clip(r["net"], 0, None) * .5).sum(), "short": r["short"].sum(), **{p: e[i] for i, p in enumerate(C.PRODUCTS)}})
        if keep:
            full[D] = r
    df = pd.DataFrame(rows).set_index("day")
    df["total"] = df[["da", "id", "bm", "response", "reserve"]].sum(axis=1)
    return (df, full) if keep else df


def annual(df, b=Battery(), col="total"):
    """£ per MW per year by period."""
    return {k: round(float(df.loc[a:z, col].mean() * 365 / b.P)) for k, (a, z) in SPLIT.items()}


DA_ONLY = Policy(eac="none", intraday=False)
POLICIES = {
    "model": Policy(),
    "model, one basket": Policy(bids=False),
    "model, no reserve": Policy(reserve=False),
    "model, no intraday": Policy(intraday=False),
    "model, no ancillary": Policy(eac="none"),
    "day-ahead only": DA_ONLY,
    "day-ahead only, yesterday's prices": replace(DA_ONLY, da="yesterday"),
    "fixed times": replace(DA_ONLY, da="fixed"),
    "yesterday's prices": Policy(da="yesterday", eac="yesterday", bids=False, shrink=0.0),
    "always DC": Policy(da="none", eac="dc"),
    "perfect, day-ahead only": replace(DA_ONLY, da="perfect"),
    "perfect": Policy(da="perfect", eac="perfect", foresight=True),
}


if __name__ == "__main__":
    import sys
    import time
    from joblib import Parallel, delayed

    from backtest import Battery, Policy, run           # picklable for the worker processes
    P = POLICIES
    t = time.time()
    res = Parallel(4)(delayed(run)(Battery(), p, "2025-07-01", "2025-12-31") for p in P.values())
    for n, r in zip(P, res):
        print(f"{n:<30}", (r[["total", "da", "id", "response", "reserve"]].mean() * 365).round(0).astype(int).to_dict(), "cycles", round(r.cycles.mean(), 2), "short", r.short.mean().round(2))
    print(time.time() - t)
