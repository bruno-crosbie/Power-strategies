"""Run the rest of a winter against every past winter of weather since 1975, starting from the stocks held on one day.

  python winter.py            this winter, plus a check on the three winters before it

Each run takes the daily temperatures of one past winter, moved to today's climate. Heating demand follows temperature. Power station demand, Norwegian and UK field
flows and LNG arrivals take week-long pieces of their own recent history around their expected level, so outages and calm weeks appear as often as they really did.
LNG, storage and the continental pipelines then cover the call by fitted responses, within their limits.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import model as m
from score import CONT_MAX, LNG_MAX

ROOT = Path(__file__).resolve().parent
PULL = 30.0                                      # days over which a storage gap is made good by extra imports. Chosen on 2023/24 and 2024/25, checked on 2025/26
FLOOR = 0.4                                      # share of the working space usually left on 31 March, chosen the same way
DRIFT = 80.0                                     # GWh a day by which a whole run may import more or less than the fit says (one standard deviation)
DRAWS = 40                                       # draws of outages, wind and cargoes for each weather year
MCM = 11.0


def temps():
    """Station temperatures scaled to Elexon's national figure, warmed to the level of the latest year."""
    t = pd.read_parquet(ROOT / "data" / "raw" / "temperature_years.parquet").temp
    e = pd.read_parquet(ROOT / "data" / "raw" / "temp.parquet").temperature
    j = pd.concat([t, e], axis=1).dropna()
    b = np.polyfit(j.temp, j.temperature, 1)
    s = (b[0] * t + b[1]).interpolate(limit=5)
    w = s[s.index.month.isin([11, 12, 1, 2, 3])]
    yr = w.index.year + (w.index.month > 6)
    a = w.groupby(yr).mean()
    slope = np.polyfit(a.index[1:-1], a.iloc[1:-1], 1)[0]
    return s.combine_first(e), slope


def temp_features(T, ix):
    c = m.calendar(ix)
    d = pd.DataFrame({"t": T, "t1": np.r_[T[0], T[:-1]], "t2": np.r_[T[0], T[0], T[:-2]]}, index=ix)
    d["cold"], d["warm"] = (4 - d["t"]).clip(lower=0), (d["t"] - 13).clip(lower=0)
    return pd.concat([d, c], axis=1)


def fit(t, T, upto):
    """Responses to temperature and the rule that shares the call, on the days up to `upto`."""
    h = t[:upto]
    ix = h.index
    X = temp_features(T.reindex(ix).interpolate(limit_direction="both").values, ix)
    out = {"ix": ix}
    win = ix.month.isin([10, 11, 12, 1, 2, 3, 4]) & (ix > pd.Timestamp(upto) - pd.Timedelta(days=1100))
    moff = h.moffat_out - h.moffat_in.fillna(0)
    for k, y in {"ldz": h.ldz, "power": h.power, "industry": h.industry, "moffat": moff}.items():
        ok = win & y.notna().values
        f = m.ridge(X[ok], y[ok].values, 3.0)
        out[k] = f
        out["r_" + k] = pd.Series(y.values - f(X), ix)[win]
    # fields: Norwegian and UK flows are low in the summer maintenance season, so the last month alone would understate winter
    fx = h.fixed
    yr = lambda d: np.column_stack([np.ones(len(d)), (d - pd.Timestamp(upto)).days / 365.25] + [g(k * 2 * np.pi * d.dayofyear / 365.25) for k in (1, 2) for g in (np.sin, np.cos)])
    ok = (ix > pd.Timestamp(upto) - pd.Timedelta(days=1100)) & fx.notna().values
    bf = np.linalg.lstsq(yr(ix[ok]), fx[ok], rcond=None)[0]
    out["season"] = lambda d: yr(d) @ bf
    out["r_fixed"] = (fx - fx.rolling(30, min_periods=10).mean().shift(1))[win].dropna()
    # cargoes: tank change plus send-out. Ships are sent where gas is needed, so arrivals follow the call of the weeks before. The rest is drawn from history.
    arr = (h.lng_stock.shift(-1) - h.lng_stock + h.lng).clip(lower=0)
    A = pd.DataFrame({"c": h.call.rolling(21, min_periods=10).mean().shift(3), "tank": h.lng_stock.rolling(7, min_periods=3).mean(), "level": arr.rolling(30, min_periods=15).mean().shift(1)})
    ok = win & A.notna().all(axis=1).values & arr.notna().values
    za = np.column_stack([np.ones(ok.sum()), A[ok]])
    out["b_arr"] = np.linalg.lstsq(za, arr[ok], rcond=None)[0]
    out["r_arr"] = pd.Series(arr[ok].values - za @ out["b_arr"], ix[ok])
    out["arr0"] = arr.dropna().iloc[-30:].tolist()
    # sharing: LNG and continent as functions of the call, its recent level, tank stock and storage stock
    cm = h.call.rolling(7, min_periods=3).mean().shift(1)
    Z = pd.DataFrame({"call": h.call, "cm": cm, "lng": h.lng_stock.shift(0), "sto": h.storage_stock, "l": h.lng.shift(1), "lc": h.continent.shift(1)})
    ok = win & Z.notna().all(axis=1).values & h.lng.notna().values & h.continent.notna().values
    zc = np.column_stack([np.ones(ok.sum()), Z[ok]])
    out["b_lng"] = np.linalg.lstsq(zc, h.lng[ok], rcond=None)[0]
    out["b_cont"] = np.linalg.lstsq(zc, h.continent[ok], rcond=None)[0]
    return out


def blocks(r, n, rng, size=7):
    v = r.dropna().values
    k = rng.integers(0, len(v) - size, n // size + 1)
    return np.concatenate([v[i:i + size] for i in k])[:n]


def simulate(t, T, slope, start, end, years, draws=DRAWS, seed=1, shock=None):
    """shock: dict(fixed=GWh a day lost, lng_in=share of cargoes that arrive, temp=degrees, cont=GWh a day most the continent can send)."""
    s = {"fixed": 0.0, "lng_in": 1.0, "temp": 0.0, "cont": CONT_MAX, **(shock or {})}
    rng = np.random.default_rng(seed)
    f = fit(t, T, start - pd.Timedelta(days=1))
    ix = pd.date_range(start, end)
    n = len(ix)
    now = t[:start].iloc[-31:]
    fx0 = now.fixed.dropna().iloc[-30:].mean()
    base0 = f["season"](now.index[-30:]).mean()
    fxd = f["season"](ix) * 1.0 + (fx0 - base0) * np.exp(-np.arange(n) / 45)
    st0, tank0 = t.storage_stock[:start].dropna().iloc[-1], t.lng_stock[:start].dropna().iloc[-1]
    dl = t.storage_deliverability[:start].dropna().iloc[-1]
    space = st0 + t.storage_space[:start].dropna().iloc[-1]
    work = float((t.storage_stock[start - pd.Timedelta(days=150):start]).max())           # the most stored in the last five months: a store that was not refilled is left out
    space = min(space, max(work, st0) * 1.05)

    inj = min(dl, float(t.injection[:start].iloc[-400:].quantile(.99)))
    c21, l0, k0 = now.call.dropna().iloc[-24:].values, now.lng.dropna().iloc[-1], now.continent.dropna().iloc[-1]
    # usual stock through the winter: 90% of the working space on 1 November to 30% on 31 March. A run below it bids for more LNG and pipeline gas
    frac = np.array([(d - pd.Timestamp(d.year - (d.month < 7), 11, 1)).days / 150 for d in ix])
    usual = space * np.clip(0.9 - (0.9 - FLOOR) * frac, FLOOR, 0.9)
    out = []
    for y in years:
        off = start.year - y
        d = [x - pd.DateOffset(years=off) for x in ix]
        tv = T.reindex(d).interpolate(limit_direction="both").values
        if np.isnan(tv).any() or len(tv) < n:
            continue
        tv = tv + slope * off * (y < 2022) + s["temp"]
        X = temp_features(tv, ix)
        base = {k: f[k](X) for k in ("ldz", "power", "industry", "moffat")}
        for _ in range(draws):
            dem = sum(base[k] for k in base) + sum(blocks(f["r_" + k], n, rng) for k in ("ldz", "power", "moffat"))
            fixed = fxd + np.clip(blocks(f["r_fixed"], n, rng), -900, 400) - s["fixed"]
            ra = blocks(f["r_arr"], n, rng, 21)
            call = dem - fixed
            stock, tank, l, kt, hist, came = st0, tank0, l0, k0, list(c21), list(f["arr0"])
            late, drift = [0.0], rng.normal(0, DRIFT)
            path = np.empty((n, 6))
            for i in range(n):
                z = np.array([1, call[i], np.mean(hist[-7:]), tank, stock, l, kt])
                lmax = max(0.0, min(LNG_MAX, (tank - 1000) / 2))
                lng = np.clip(f["b_lng"] @ z + max(0.0, usual[i] - stock) / PULL / 2, min(150, lmax), lmax)
                behind = max(0.0, usual[i] - stock) / PULL
                con = np.clip(f["b_cont"] @ z + drift + behind / 2, -CONT_MAX, s["cont"])
                sto = call[i] - lng - con
                top, low = min(dl, stock), -min(inj, space - stock)
                if sto > top:                                                    # storage is not enough: LNG first, then the continent
                    x = sto - top; a = min(x, lmax - lng); lng += a; x -= a
                    a = min(x, s["cont"] - con); con += a; sto = top
                elif sto < low:
                    x = low - sto; a = min(x, lng - min(150, lmax)); lng -= a; x -= a
                    con -= min(x, con + CONT_MAX); sto = low
                short = max(0.0, call[i] - lng - con - sto)
                path[i] = call[i], stock, tank, lng, con, lmax + top + s["cont"] - call[i]
                path[i, 0] = dem[i]
                stock = min(max(stock - sto, 0), space)
                want = f["b_arr"] @ np.array([1, np.mean(hist[-24:-3]), tank, np.mean(came[-30:])])
                late.append(behind)
                ship = max(0.0, want + ra[i] + np.mean(late[-14:]) / 2 + max(0.0, 6000 - tank) / PULL) * s["lng_in"]
                came.append(max(0.0, want + ra[i]))
                tank = min(max(tank - lng + ship, 0), 14500)
                l, kt = lng, con
                hist.append(call[i])
                if short > 1e-6:
                    path[i, 5] = -short
            out.append((y, path))
    return ix, out


def summary(ix, out):
    P = np.stack([p for _, p in out])
    y = np.array([a for a, _ in out])
    dem, sto, tank, lng, con, mar = [P[:, :, i] for i in range(6)]
    q = lambda a: {k: np.round(np.quantile(a, v, axis=0), 0).tolist() for k, v in (("p05", .05), ("p25", .25), ("p50", .5), ("p75", .75), ("p95", .95))}
    byyear = {int(k): {"end_stock": round(float(np.median(sto[y == k, -1]))), "low_stock": round(float(np.median(sto[y == k].min(axis=1)))), "peak_demand": round(float(np.median(dem[y == k].max(axis=1)))),
                       "low_margin": round(float(np.median(mar[y == k].min(axis=1)))), "tight": round(float((mar[y == k].min(axis=1) < 72 * MCM).mean()), 3)} for k in np.unique(y)}
    return {"days": [f"{d:%F}" for d in ix], "runs": len(out), "years": len(byyear), "stock": q(sto), "demand": q(dem), "margin": q(mar), "tank": q(tank),
            "p_short": float((mar.min(axis=1) < 0).mean()), "p_tight": float((mar.min(axis=1) < 72 * MCM).mean()), "tight_days": float((mar < 72 * MCM).sum(axis=1).mean()),
            "p_stock_low": float((sto.min(axis=1) < 3000).mean()), "peak_demand": np.quantile(dem.max(axis=1), [.05, .5, .95]).round().tolist(), "by_year": byyear}


def main():
    t = pd.read_parquet(ROOT / "data" / "table.parquet")
    T, slope = temps()
    print("winter warming, degrees a year:", round(slope, 3))
    start = t.storage_stock.dropna().index[-1]
    end = pd.Timestamp(start.year + (start.month > 4), 3, 31)
    years = range(1976, start.year + (start.month < 7))
    R = {"start": f"{start:%F}", "warming": slope, "mcm": MCM}
    ix, o = simulate(t, T, slope, start, end, years)
    R["now"] = summary(ix, o)
    CASES = {"langeled": ("Langeled pipeline out", {"fixed": float(t.norway_langeled[:start].dropna().iloc[-30:].mean())}), "cargoes": ("A third fewer LNG cargoes", {"lng_in": 2 / 3}), "cold": ("2 °C colder throughout", {"temp": -2.0}),
             "continent": ("Continent sends nothing", {"cont": 0.0}), "all": ("Cold, fewer cargoes and no continental gas", {"temp": -2.0, "lng_in": 2 / 3, "cont": 0.0})}
    R["cases"] = {}
    for k, (nm, sh) in CASES.items():
        a = summary(*simulate(t, T, slope, start, end, years, draws=10, shock=sh))
        R["cases"][k] = {"name": nm, **{q: a[q] for q in ("p_short", "p_tight", "tight_days", "p_stock_low", "peak_demand", "stock", "days")}}
        print(nm, a["p_short"], a["p_tight"], a["tight_days"], a["stock"]["p50"][-1])
    # check: start on 1 November of earlier winters, knowing only what was known then
    R["check"] = []
    for y in (2023, 2024, 2025):
        s0, e0 = pd.Timestamp(y, 11, 1), pd.Timestamp(y + 1, 3, 31)
        a = summary(*simulate(t, T, slope, s0, e0, range(1976, y), draws=6))
        act = t.storage_stock[s0:e0]
        lo, hi = np.array(a["stock"]["p05"]), np.array(a["stock"]["p95"])
        R["check"].append({"winter": f"{y}/{str(y + 1)[2:]}", "days": a["days"], "stock": a["stock"], "actual": [None if np.isnan(v) else round(float(v)) for v in act], "inside_90": float(((act.values >= lo) & (act.values <= hi)).mean()),
                           "peak_model": a["peak_demand"], "peak_actual": round(float(t.demand[s0:e0].max() - t.injection[s0:e0].mean() * 0)), "end_model": [a["stock"][k][-1] for k in ("p05", "p50", "p95")]})
        print(R["check"][-1]["winter"], R["check"][-1]["inside_90"], R["check"][-1]["end_model"], act.iloc[-1], R["check"][-1]["peak_model"], R["check"][-1]["peak_actual"])
    json.dump(R, open(ROOT / "results" / "winter.json", "w"))
    n = R["now"]
    print({k: n[k] for k in ("runs", "years", "p_short", "p_tight", "tight_days", "p_stock_low", "peak_demand")}, [n["stock"][k][-1] for k in n["stock"]])


if __name__ == "__main__":
    main()
