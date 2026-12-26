"""Turn the raw downloads into model inputs.

  half_hourly()   outturn inputs, half-hour by half-hour, for the "explain" run
  forecast()      inputs known at 09:00 on the day before delivery, hourly, for the "forecast" run
  units(end)      running cost of each gas unit, learnt from when it chose to run up to `end`
"""
from __future__ import annotations

import warnings
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW, OUT = ROOT / "data" / "raw", ROOT / "data"
UK = "Europe/London"
D = pd.Timedelta(days=1)
CPS = 3.31                 # Carbon Price Support on gas, GBP per MWh of gas (HMRC, GBP 0.00331 per kWh, April 2016 to March 2028)
CO2 = 0.183                # t CO2 per MWh of gas, higher heating value
CABLES = {"INTFR": "FR", "INTIFA2": "FR", "INTELEC": "FR", "INTNEM": "BE", "INTNED": "NL", "INTNSL": "NO_1", "INTVKL": "DK_1",
          "INTIRL": "IE_SEM", "INTEW": "IE_SEM", "INTGRNL": "IE_SEM"}
MARKETS = ["FR", "BE", "NL", "NO_1", "DK_1", "IE_SEM"]
RATING = {"INTFR": 2000, "INTIFA2": 1000, "INTELEC": 1000, "INTNEM": 1000, "INTNED": 1000, "INTNSL": 1400, "INTVKL": 1400, "INTIRL": 500,
          "INTEW": 500, "INTGRNL": 500}
ELEXON_FORECASTS = {"wind": ("WINDFOR", "generation", {}), "demand": ("NDF", "demand", {"boundary": "N"})}
EFF = np.array([.30, .34, .38, .41, .43, .45, .47, .49, .51, .53, .55])     # efficiency groups, higher heating value


def raw(name):
    return pd.read_parquet(RAW / f"{name}.parquet")


def series(name, col="v"):
    return raw(name).set_index("t")[col]


def local_day(t):
    return t.tz_convert(UK).tz_localize(None).normalize()


@lru_cache
def fuel_cost():
    """GBP per MWh of gas including carbon, by day, with the gas price on its own."""
    g = raw("gas").set_index("day").v
    g = g.reindex(pd.date_range(g.index.min(), pd.Timestamp.now().normalize() + 3 * D)).ffill()
    c = pd.read_csv(ROOT / "inputs" / "uk_carbon.csv")
    c = pd.Series(c.gbp_per_t.values, pd.PeriodIndex(c.month, freq="M").to_timestamp())
    c = c.reindex(pd.date_range(c.index.min(), g.index.max(), freq="D")).ffill().reindex(g.index)
    # what could be known two days before delivery: the gas price of that day and the carbon average of the last complete month
    k = c.groupby(c.index.to_period("M")).first()
    known = pd.Series(k.shift(1).reindex(c.index.to_period("M")).values, c.index)
    return pd.DataFrame({"gas": g, "carbon": c, "F": g + CPS + CO2 * c, "carbon_known": known, "F_known": g + CPS + CO2 * known})


@lru_cache
def outage_days():
    """Available MW by day: one column per fuel, and per unit for gas."""
    a = raw("availability")
    idx = pd.date_range(a.day.min(), a.day.max())
    fuel = a.groupby(["day", "fuel"]).mw.sum().unstack().reindex(idx).ffill()
    gas = a[a.fuel.isin(["CCGT", "OCGT"])]
    # a day with a missing file keeps the day before; a unit absent from a file that exists is unavailable
    unit = gas.pivot(index="day", columns="unit", values="mw").fillna(0).reindex(idx).ffill()
    kind = gas.drop_duplicates("unit", keep="last").set_index("unit").fuel
    return fuel, unit, kind


def units(end, start="2022-01-01"):
    """Revealed running cost. For each unit and day: did it run, given the mean price of its best eight hours (P) and the gas and carbon cost (F)?
    Logit: run ~ a + b P - c F, so the gas used per MWh of power is c / b and its efficiency b / c. Shrunk towards the fleet where a unit is
    always on, always off or rarely seen."""
    from sklearn.linear_model import LogisticRegression
    _, av, kind = outage_days()
    s = raw("schedule")
    s = s[(s.t >= pd.Timestamp(start, tz="UTC")) & (s.t < pd.Timestamp(end, tz="UTC")) & (s.mw > 0)]
    s = s[s.unit.isin(kind.index)]
    s["day"] = local_day(pd.DatetimeIndex(s.t))
    e = s.groupby(["day", "unit"]).mw.sum().unstack().fillna(0) / 2             # MWh per day
    a = series("auction")
    p = pd.DataFrame({"day": local_day(a.index), "p": a.values})
    P = p.groupby("day").p.apply(lambda x: np.sort(x.values)[-8:].mean())
    base = p.groupby("day").p.mean()
    F = fuel_cost().F
    rows = []
    for u in kind.index:
        cap = av[u].reindex(e.index).fillna(0) if u in av else None
        big = av[u].max()
        ok = cap > .3 * big
        y = (e[u].reindex(e.index).fillna(0) > 3 * .5 * big).astype(int)[ok] if u in e else pd.Series(0, e.index)[ok]
        if len(y) < 60 or big < 20:
            continue
        r = {"unit": u, "fuel": kind[u], "mw": big, "days": len(y), "run": y.mean(),
             "load": (e[u].reindex(y.index).fillna(0) / (24 * big)).mean() if u in e else 0.}
        if .03 < y.mean() < .96 and y.sum() > 15:
            X = pd.DataFrame({"P": P.reindex(y.index), "F": F.reindex(y.index)}).ffill()
            f = LogisticRegression(C=1e4, max_iter=2000).fit(X / 50, y)
            b, c = f.coef_[0]
            r["eff"], r["adder"] = -b / c if c < 0 else np.nan, -f.intercept_[0] / b * 50 if b > 0 else np.nan
            z = f.decision_function(X / 50)
            r["right"] = ((z > 0) == y).mean()
        rows.append(r)
    x = pd.DataFrame(rows).set_index("unit")
    # One number per unit: the efficiency that puts its break-even price in the right place at the average fuel cost of the window, adder at 4 GBP
    m = F[F.index.isin(e.index)].mean()
    be = m / x.eff + x.adder
    x["eff1"] = m / (be - 4)
    prior = {"CCGT": .48, "OCGT": .32}
    pr = x.fuel.map(prior)
    pr = pr.where(~((x.fuel == "CCGT") & (x.run < .03)), .40)
    x["used"] = x.eff1.where(x.eff1 > 0).fillna(pr).clip(.29, .56)
    x.loc[x.eff1 < 0, "used"] = .56                                         # breaks even below the adder: one of the cheapest
    x.loc[(x.fuel == "OCGT"), "used"] = x.used.clip(upper=.34)
    x["always"] = x.run >= .96
    return x


def gas_groups(u):
    """Available MW by day in each efficiency group, and the must-run part (units that run whatever the price, at their usual output)."""
    _, av, kind = outage_days()
    eff = u.used.reindex(av.columns)
    eff = eff.fillna(kind.reindex(av.columns).map({"CCGT": .50, "OCGT": .33}))
    k = np.abs(eff.values[:, None] - EFF[None]).argmin(1)
    fixed = u.load.where(u.always, 0).reindex(av.columns).fillna(0)
    g = np.stack([(av * (1 - fixed)).values[:, k == j].sum(1) for j in range(len(EFF))], 1)
    return pd.DataFrame(g, av.index, [f"g{j}" for j in range(len(EFF))]), (av * fixed).sum(axis=1)


def _common(x, day, u, fuel_lag):
    """Columns that depend on the day only."""
    fuel, _, _ = outage_days()
    g, must = gas_groups(u)
    fc = fuel_cost()
    lagged = fc.shift(fuel_lag, freq="D")
    k = "_known" if fuel_lag else ""
    x["F"], x["gas"], x["carbon"] = (lagged[c].reindex(day).values for c in ("F" + k, "gas", "carbon" + k))
    for c in g:
        x[c] = g[c].reindex(day).values
    x["must"] = must.reindex(day).values
    x["bio"], x["ps"], x["bat"] = (fuel[c].reindex(day).values for c in ("BIOMASS", "PS", "OTHER"))
    x["coal"] = fuel.COAL.reindex(day).fillna(0).values
    x["nuc_av"] = fuel.NUCLEAR.reindex(day).values
    for c in CABLES:
        x[c] = fuel[c].reindex(day).fillna(0).clip(upper=RATING[c]).values
    return x


@lru_cache
def outturn():
    """Half-hourly outturn: generation by fuel, demand, wind before curtailment, prices."""
    w = raw("fuel").pivot(index="t", columns="fuel", values="mw")
    w = w.resample("30min").first()
    h = pd.DataFrame({"wind_metered": w.WIND, "nuclear": w.NUCLEAR, "hydro": w.NPSHYD, "ccgt": w.CCGT, "ocgt": w.OCGT, "coal_out": w.COAL,
                      "biomass_out": w.BIOMASS, "ps_out": w.PS, "other_out": w.OTHER})
    h["imports"] = w[[c for c in CABLES]].sum(axis=1)
    for c in CABLES:
        h[f"flow_{c}"] = w[c].fillna(0)
    h["curtailed"] = series("curtailed").reindex(h.index)
    last = raw("curtailed").t.max()
    h.loc[h.index <= last, "curtailed"] = h.curtailed.fillna(0)
    h["wind"] = h.wind_metered + h.curtailed.fillna(0)
    h["demand"] = series("demand").reindex(h.index)
    h.loc[(h.demand < 10000) | (h.demand > 60000), "demand"] = np.nan
    h.loc[h.wind_metered < 1, "wind"] = np.nan
    s = raw("solar").set_index("t")
    h["solar"] = s.v.reindex(h.index)
    h["mid"], h["mid_volume"] = series("mid").reindex(h.index), series("mid", "volume").reindex(h.index)
    y = raw("system").set_index("t")
    h["sip"], h["niv"] = y.sip.reindex(h.index), y.niv.reindex(h.index)
    h["da"] = series("auction").reindex(h.index.floor("h")).values
    e = raw("europe").set_index("t")
    gbp = 0.86
    for m in MARKETS:
        h[f"p_{m}"] = (e[m] * gbp).reindex(h.index.floor("h")).ffill(limit=6).values
    return h


def half_hourly(u):
    h = outturn().copy()
    day = local_day(h.index)
    x = _common(h, day, u, 0)
    x["day"] = day
    x["half"] = 30
    return x[x.index >= "2022-01-02"]


def history(issue):
    """Forecasts of the weather engine as they were issued (branch weather-engine, weather-engine/results)."""
    for d in (ROOT / "data" / "weather", ROOT.parent / "weather-engine" / "results"):
        if (d / f"history_{issue}.parquet").exists():
            return pd.read_parquet(d / f"history_{issue}.parquet")
    raise FileNotFoundError(f"history_{issue}.parquet: copy it from weather-engine/results to data/weather")


def with_units(x, u):
    """The same inputs with another table of unit costs."""
    x = x.copy()
    g, must = gas_groups(u)
    for c in g:
        x[c] = g[c].reindex(x.day).values
    x["must"] = must.reindex(x.day).values
    return x


def forecast(u, issue="auction"):
    """Hourly inputs known at 09:00 on D-1 (issue "auction"), or two hours before the hour (issue "2h", neighbours' auction results then known)."""
    w = history(issue)
    o = outturn()
    H = o.resample("h").mean(numeric_only=True)
    idx = w.index[w.index >= pd.Timestamp("2022-01-02", tz="UTC")].astype("datetime64[ns, UTC]")
    w.index = w.index.astype("datetime64[ns, UTC]")
    day = local_day(idx)
    x = pd.DataFrame(index=idx)
    for a, b in (("wind", "wind_p"), ("demand", "demand_p"), ("solar", "solar_p")):
        x[a] = w[b].reindex(idx).values if b in w else np.nan
    x["wind_op"], x["demand_op"] = w.wind_op.reindex(idx).values, w.demand_op.reindex(idx).values
    x["miss"] = w.residual_miss.reindex(idx).values
    x["demand"] = x.demand.fillna(x.demand_op)
    # hydro: mean of the same hour over the seven days ending two days before delivery; nuclear: availability times its recent delivered share
    hyd = H.hydro.rolling(24 * 7, min_periods=48).mean()
    fuel, _, _ = outage_days()
    share = (H.nuclear.groupby(local_day(H.index)).mean() / fuel.NUCLEAR).clip(.7, 1.1).rolling(14, min_periods=3).median().shift(2, freq="D")
    x["hydro"] = hyd.reindex(idx - 2 * D).values
    x = _common(x, day, u, 2)
    x["nuclear"] = x.nuc_av * share.reindex(day).values
    x["da"] = series("auction").reindex(idx).values
    x["mid"] = H["mid"].reindex(idx).values
    x["sip"] = H["sip"].reindex(idx).values
    # neighbours: their auction for day D has not happened yet
    e = raw("europe").set_index("t").reindex(pd.date_range(idx.min() - 30 * D, idx.max(), freq="h")).ffill(limit=6) * .86
    for m in MARKETS:
        x[f"p_{m}"] = neighbour(e[m], x, idx, day) if issue == "auction" else e[m].reindex(idx).values
        x[f"a_{m}"] = e[m].reindex(idx).values
    x["day"] = day
    x["half"] = 60
    return x


def neighbour(s, x, idx, day):
    """Forecast of a neighbour's hourly price for D from its prices to D-1, and GB wind, demand and gas. Ridge, refitted monthly on 18 months."""
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    f = pd.DataFrame({"y": s.reindex(idx).values, "l1": s.reindex(idx - D).values, "l2": s.reindex(idx - 2 * D).values, "l7": s.reindex(idx - 7 * D).values}, idx)
    dm = s.groupby(local_day(s.index)).mean()
    f["m1"], f["m7"] = dm.shift(1, freq="D").reindex(day).values, dm.rolling(7).mean().shift(1, freq="D").reindex(day).values
    for c in ("wind", "demand", "solar"):
        f[c] = x[c].values / 1000
        f[c + "_1"] = f[c].shift(24)
    f["F"] = x.F.values
    dow, hr = idx.tz_convert(UK).dayofweek, idx.tz_convert(UK).hour
    f["sat"], f["sun"], f["mon"] = (dow == 5) * 1., (dow == 6) * 1., (dow == 0) * 1.
    for h in range(0, 24):
        f[f"h{h}"] = (hr == h) * 1.
    X = [c for c in f if c != "y"]
    out = pd.Series(np.nan, idx)
    ok = f[X].notna().all(axis=1)
    for m in pd.date_range(pd.Timestamp("2022-01-01", tz="UTC"), idx.max(), freq="MS"):
        te = ok & (idx >= m) & (idx < m + pd.offsets.MonthBegin(1))
        tr = ok & f.y.notna() & (idx < m - D) & (idx >= m - pd.DateOffset(months=18))
        if te.sum() == 0:
            continue
        if tr.sum() < 24 * 60:
            out[te] = f.l1[te]
            continue
        r = make_pipeline(StandardScaler(), Ridge(3.)).fit(f.loc[tr, X], f.y[tr] - f.m1[tr])
        out[te] = r.predict(f.loc[te, X]) + f.m1[te]
    return out.fillna(f.l1).values


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    u = units("2025-01-01")
    print(u.sort_values("used").round(3).to_string())
    u.to_csv(ROOT / "inputs" / "gas_units.csv", float_format="%.4f")
