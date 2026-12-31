"""Model inputs, hour by hour, for five linked markets. GW and EUR/MWh.

  python build.py       writes data/table.parquet and data/fleet.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=pd.errors.PerformanceWarning)
ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
sys.path.insert(0, str(ROOT.parent / "gb-model"))
D = pd.Timedelta(days=1)
Z = ["GB", "FR", "DE", "BE", "NL"]
TZ = {"GB": "Europe/London", "FR": "Europe/Paris", "DE": "Europe/Berlin", "BE": "Europe/Brussels", "NL": "Europe/Amsterdam"}
# efficiency groups, lower heating value
GAS_EFF = np.array([.33, .38, .43, .48, .53, .57, .605])
COAL_EFF = np.array([.35, .39, .43, .46])
LIG_EFF = np.array([.33, .37, .42])
OUTER = ["ES", "IT_NORD", "CH", "AT", "CZ", "PL", "DK_1", "NO", "SE", "IE_SEM"]
RATING = {"INTFR": 2, "INTIFA2": 1, "INTELEC": 1, "INTNEM": 1, "INTNED": 1, "INTNSL": 1.4, "INTVKL": 1.4, "INTIRL": .5, "INTEW": .5, "INTGRNL": .5}

# Belgian reactors: net GW, last day in service. Outages longer than a month, from the operator and the press (see README)
BE_NUC = {"Doel 1": (.445, "2025-02-14"), "Doel 2": (.445, "2025-11-30"), "Doel 3": (1.006, "2022-09-23"), "Doel 4": (1.026, None),
          "Tihange 1": (.962, "2025-09-30"), "Tihange 2": (1.008, "2023-01-31"), "Tihange 3": (1.030, None)}
BE_OUT = [("Doel 4", "2025-06-30", "2025-10-08"), ("Tihange 3", "2025-04-05", "2025-07-10"), ("Doel 4", "2026-04-01", "2026-11-01"), ("Tihange 3", "2026-04-04", "2026-10-17")]
NL_OUT = [("2023-03-31", "2023-05-01"), ("2024-04-05", "2024-06-17"), ("2025-04-04", "2025-04-29"), ("2026-04-03", "2026-06-09")]


def hourly(s):
    return s.resample("h").mean()


def daily(s, idx, tz="Europe/Brussels"):
    """A daily series (day labels without time zone) at hourly steps."""
    d = idx.tz_convert(tz).tz_localize(None).normalize()
    full = s[~s.index.duplicated(keep="last")].sort_index()
    full = full.reindex(pd.date_range(min(full.index.min(), d.min()), max(full.index.max(), d.max()))).ffill().bfill()
    return full.reindex(d).values


def efficiency(fuel, tech, year):
    y = 1990 if pd.isna(year) else year
    if fuel == "Hard Coal":
        return float(np.interp(y, [1970, 1985, 1995, 2010, 2015], [.35, .38, .42, .455, .46]))
    if fuel == "Lignite":
        return float(np.interp(y, [1970, 1985, 1997, 2003, 2012], [.33, .35, .39, .42, .43]))
    if tech == "CCGT":
        return float(np.interp(y, [1985, 1995, 2002, 2010, 2020], [.46, .52, .56, .585, .61]))
    if tech == "Steam Turbine":
        return .38
    return .40 if y > 2005 else .34


def fleet():
    """Fossil stations of the four continental markets, one row per station."""
    p = pd.read_csv(ROOT / "inputs" / "stations.csv")
    p["eff"] = [efficiency(f, t, y) for f, t, y in zip(p.fuel, p.tech, p.year_in)]
    return p


def fleet_groups(p, idx):
    """GW installed in each efficiency group by hour (stations enter and leave service)."""
    out = {}
    yr = idx.year + (idx.dayofyear - 1) / 365.
    for z in Z[1:]:
        for fuel, eff, tag in (("Natural Gas", GAS_EFF, "g"), ("Hard Coal", COAL_EFF, "c"), ("Lignite", LIG_EFF, "l")):
            q = p[(p.zone == z) & (p.fuel == fuel)]
            g = np.zeros((len(idx), len(eff)))
            for r in q.itertuples():
                on = (yr >= (r.year_in if pd.notna(r.year_in) else 0)) & (yr < (r.year_out if pd.notna(r.year_out) else 9999))
                g[:, np.abs(eff - r.eff).argmin()] += on * r.mw / 1e3
            for j in range(len(eff)):
                out[f"{z}_{tag}{j}"] = g[:, j]
        q = p[(p.zone == z) & (p.fuel == "Oil")]
        out[f"{z}_oil"] = np.full(len(idx), q.mw.sum() / 1e3)
    return out


def france():
    a = [pd.read_csv(RAW / f"fr_{y}.csv", sep=";", low_memory=False) for y in (2022, 2023, 2024, 2025, 2026)] + [pd.read_csv(RAW / "fr_tr.csv", sep=";")]
    f = pd.concat(a)
    f.index = pd.to_datetime(f.iloc[:, 0], utc=True)
    f = f.iloc[:, 1:].apply(pd.to_numeric, errors="coerce")
    return hourly(f[~f.index.duplicated(keep="last")].sort_index()) / 1e3


def gb(idx):
    """Inputs of the GB market model in this repository, averaged to hours."""
    import importlib.util
    s = importlib.util.spec_from_file_location("gb_build", ROOT.parent / "gb-model" / "build.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    u = pd.read_csv(ROOT.parent / "gb-model" / "inputs" / "gas_units.csv", index_col=0)
    h = m.half_hourly(u)
    keep = ["demand", "wind", "nuclear", "hydro", "F", "must", "bio", "coal", "ps", "bat", "da"] + [f"g{j}" for j in range(len(m.EFF))] + list(m.CABLES) + [f"flow_{c}" for c in m.CABLES] + ["ccgt", "ocgt", "biomass_out", "ps_out"]
    x = hourly(h[keep]).reindex(idx)
    k = [c for c in keep if c not in ("F", "da")]
    x[k] = x[k] / 1e3
    return x, m.EFF


def nuclear_be(idx):
    v = np.zeros(len(idx))
    for n, (mw, last) in BE_NUC.items():
        on = np.ones(len(idx), bool) if last is None else idx < pd.Timestamp(last, tz="UTC") + D
        for u, a, b in BE_OUT:
            if u == n:
                on &= ~((idx >= pd.Timestamp(a, tz="UTC")) & (idx < pd.Timestamp(b, tz="UTC")))
        v += on * mw
    return v


def table():
    p = pd.read_parquet(RAW / "production.parquet")
    e = pd.read_parquet(RAW / "prices.parquet")
    p.index, e.index = pd.to_datetime(p.index, utc=True), pd.to_datetime(e.index, utc=True)
    idx = pd.date_range("2023-01-01", "2026-11-30 22:00", freq="h", tz="UTC")
    x = pd.DataFrame(index=idx)
    x["day"] = idx.tz_convert("Europe/Brussels").tz_localize(None).normalize()

    # fuel: EUR per MWh of fuel, lower heating value, and EUR/t
    ttf = pd.read_parquet(RAW / "ttf.parquet").ttf
    fx = pd.read_parquet(RAW / "fx.parquet").gbp_per_eur
    cc = pd.read_csv(ROOT / "inputs" / "coal_carbon.csv")
    cc.index = pd.to_datetime(cc.month) + pd.Timedelta(days=14)
    cc = cc[["coal_eur_mwh_th", "eua"]].reindex(pd.date_range(cc.index.min(), "2026-12-31")).interpolate().ffill()
    x["ttf"] = daily(ttf.shift(1, freq="D"), idx)                    # the day-ahead auction sees the close of the day before
    x["fx"] = daily(fx, idx)
    x["coalp"], x["eua"] = daily(cc.coal_eur_mwh_th, idx), daily(cc.eua, idx)
    x["Fg"] = x.ttf / .901 + .202 * x.eua
    x["Fc"] = x.coalp + .340 * x.eua
    x["Fl"] = 6. + .400 * x.eua
    x["Fo"] = 50. + .27 * x.eua

    w = pd.read_parquet(RAW / "weather.parquet")
    hdd = (15.5 - w[["FR_temp", "DE_temp"]].rolling(24, min_periods=1).mean()).clip(lower=0).reindex(idx).interpolate()
    x["FR_hdd"], x["DE_hdd"] = hdd.FR_temp, hdd.DE_temp
    x["BE_hdd"] = x["NL_hdd"] = hdd.mean(axis=1)

    # demand, wind, solar
    f = france().reindex(idx)
    for z, s in (("DE", "DE_LU"), ("BE", "BE"), ("NL", "NL")):
        for a, b in (("load", "load"), ("wind", "wind"), ("sun", "solar")):
            x[f"{z}_{a}"] = p[f"{s}_{b}"].reindex(idx).interpolate(limit=3) / 1e3
    x["FR_load"], x["FR_wind"], x["FR_sun"] = (f[c].interpolate(limit=3) for c in ("consommation", "eolien", "solaire"))
    # Dutch solar is almost absent from the ENTSO-E outturn: shape of Belgian (70%) and German (30%) solar, 1 GW on average, scaled in the fit
    be, de = x.BE_sun / x.BE_sun["2023":"2024"].mean(), x.DE_sun / x.DE_sun["2023":"2024"].mean()
    x["NL_sun"] = .7 * be + .3 * de
    # output that does not depend on price
    river = f.hydraulique_fil_eau_eclusee.rolling(72, min_periods=12).mean().interpolate().ffill()
    x["FR_run"] = f.hydraulique_fil_eau_eclusee.interpolate(limit=6) + f.bioenergies.interpolate(limit=6)
    x["DE_run"] = 4.4 + 1.6 * np.sqrt(river / river.mean())
    x["BE_run"], x["NL_run"] = .55, 1.1
    # nuclear available: highest output within two days either side in France, public outage dates in Belgium and the Netherlands
    x["FR_nuc"] = f.nucleaire.rolling(97, center=True, min_periods=24).max().ffill()
    x["FR_nuc_out"] = f.nucleaire
    x["BE_nuc"] = .93 * nuclear_be(idx)
    nl = np.full(len(idx), .485)
    for a, b in NL_OUT:
        nl[(idx >= pd.Timestamp(a, tz="UTC")) & (idx < pd.Timestamp(b, tz="UTC"))] = 0
    x["NL_nuc"], x["DE_nuc"] = nl, np.where(idx < pd.Timestamp("2023-04-15 22:00", tz="UTC"), 3.0, 0.)
    # reservoirs: the energy of the day is given, the hours are chosen by price
    x["FR_res"] = f.hydraulique_lacs.groupby(x.day).transform("mean")
    x["DE_res"] = x["BE_res"] = x["NL_res"] = 0.
    yr = (idx - idx[0]) / (365.25 * D)
    x["FR_sto"], x["DE_sto"], x["BE_sto"], x["NL_sto"] = 3.6 + .15 * yr, 6.0 + .6 * yr, 1.2 + .1 * yr, .1 + .15 * yr
    p_ = fleet()
    for k, v in fleet_groups(p_, idx).items():
        x[k] = v  # noqa

    g, eff = gb(idx)
    for c in g:
        x["GB_" + c] = g[c]
    x["GB_F"] = x.GB_F / x.fx                                       # EUR per MWh of gas, higher heating value, with UK carbon costs
    for n, cs in (("FR", ("INTFR", "INTIFA2", "INTELEC")), ("BE", ("INTNEM",)), ("NL", ("INTNED",)), ("NO", ("INTNSL",)), ("DK", ("INTVKL",)), ("IE", ("INTIRL", "INTEW", "INTGRNL"))):
        x[f"cap_GB{n}"] = sum(x["GB_" + c].clip(upper=RATING[c]) for c in cs)
        x[f"act_GB{n}"] = sum(x["GB_flow_" + c] for c in cs)
    # actual prices and flows, used as targets only
    x["P_GB"] = x.GB_da / x.fx
    for z, s in (("FR", "FR"), ("DE", "DE_LU"), ("BE", "BE"), ("NL", "NL")):
        x["P_" + z] = e[s].reindex(idx)
    for a, b in (("GB", "angleterre"), ("ES", "espagne"), ("IT", "italie"), ("CH", "suisse"), ("CORE", "allemagne_belgique")):
        x[f"act_FR{a}"] = f["ech_comm_" + b]                          # imports positive
    df = pd.read_parquet(RAW / "de_flows.parquet")
    for c in df:
        x[f"act_DE{c}"] = daily(df[c], idx)
    # markets around the five: own fundamentals, and actual price as a regression target
    for m in ("ES", "IT_NORD", "AT", "CZ", "PL", "DK_1"):
        for k in ("load", "wind", "solar"):
            x[f"o_{m}_{k}"] = p[f"{m}_{k}"].reindex(idx).interpolate(limit=30).ffill() / 1e3
    for m, s in (("ES", "ES"), ("IT_NORD", "IT_NORD"), ("CH", "CH"), ("AT", "AT"), ("CZ", "CZ"), ("PL", "PL"), ("DK_1", "DK_1"), ("NO", "NO_1"), ("SE", "SE_3"), ("IE_SEM", "IE_SEM")):
        x["O_" + m] = e[s].reindex(idx)
    lag = e[["NO_1", "SE_3"]].rolling(14 * 24, min_periods=100).mean().shift(8 * 24).reindex(idx)
    x["lag_NO"], x["lag_SE"] = lag.NO_1, lag.SE_3
    return x


if __name__ == "__main__":
    x = table()
    x.to_parquet(ROOT / "data" / "table.parquet")
    print(x.shape)
    print(x.groupby(x.index.year).mean(numeric_only=True).T.round(2).to_string())
    n = x.isna().sum()
    print(n[n > 0].to_string())
