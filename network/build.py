"""Join the downloads into one row per half-hour. Key: UK settlement date and period (d, sp).

  python build.py          writes table.parquet (half-hours), units.parquet (accepted actions by unit and month) and days.parquet
"""
from __future__ import annotations

import glob

import numpy as np
import pandas as pd

import zones
from fetch import DATA, neso_csv

# the name of a boundary in the day-ahead file has changed over time; later names win where both are present
NAMES = {"B2": ["SSEN_S"], "B4": ["SSE_SP", "SSE_SP2"], "B5": ["NKILGRMO", "NKILGRMO1", "SSE_GRMO"], "B6": ["SCOTEX"], "B7": ["HARSPNBLY"], "B7a": ["SHARN", "SSHARN", "SSHARN3"],
         "B9": ["FLOWSTH"], "NW": ["GM_SNOW5A"], "HUM": ["DRESHEX1"], "LON": ["SEIMP", "SEIMPPR23"], "EST": ["ESTEX"]}
OPEN = 9999                                                         # limits of 10,000 MW and more mean "no limit set"


def limits():
    """Day-ahead flow and limit by boundary. For B5 two cut lines exist; the one with the larger excess is used."""
    d = neso_csv("day-ahead-constraint-flows-and-limits")
    d.columns = ["g", "t", "lim", "flow"]
    d["t"] = pd.to_datetime(d.t, format="ISO8601")
    d = d.dropna().drop_duplicates(["g", "t"], keep="last")          # the doubled autumn hour keeps its second value
    d["d"], d["sp"] = d.t.dt.strftime("%Y-%m-%d"), d.t.dt.hour * 2 + d.t.dt.minute // 30 + 1
    out = []
    for b, names in NAMES.items():
        x = d[d.g.isin(names)].copy()
        x["ex"] = x.flow - x.lim
        x = x.sort_values("ex").drop_duplicates(["d", "sp"], keep="last").set_index(["d", "sp"])[["lim", "flow"]]
        out.append(x.rename(columns={"lim": f"lim_{b}", "flow": f"flow_{b}"}))
    return pd.concat(out, axis=1).sort_index()


def costs():
    """Daily constraint cost by reason, and thermal cost by boundary group, pounds."""
    b = neso_csv("constraint-breakdown")
    b.columns = ["d", "loss_gbp", "inertia_gbp", "voltage_gbp", "thermal_gbp", "loss_mwh", "inertia_mwh", "voltage_mwh", "thermal_mwh"]
    c = neso_csv("thermal-constraint-costs")
    c.columns = ["d", "g", "c"]
    for x in (b, c):
        for k in x.columns.difference(["d", "g"]):
            x[k] = pd.to_numeric(x[k].astype(str).str.replace(",", ""), errors="coerce")
        x["d"] = pd.to_datetime(x.d, format="mixed").dt.strftime("%Y-%m-%d")
    c = c.drop_duplicates(["d", "g"]).pivot(index="d", columns="g", values="c").add_prefix("grp_")
    return b.drop_duplicates("d").set_index("d").join(c, how="outer").sort_index()


def demand():
    h = neso_csv("historic-demand-data", "202")
    if "FORECAST_ACTUAL_INDICATOR" in h:
        h = h[h.FORECAST_ACTUAL_INDICATOR.fillna("A") == "A"]
    h["d"] = pd.to_datetime(h.SETTLEMENT_DATE, format="mixed").dt.strftime("%Y-%m-%d")
    k = {"ND": "nd", "ENGLAND_WALES_DEMAND": "ewd", "EMBEDDED_WIND_GENERATION": "ewind", "EMBEDDED_WIND_CAPACITY": "ewcap", "EMBEDDED_SOLAR_GENERATION": "esolar", "SCOTTISH_TRANSFER": "xfer", "MOYLE_FLOW": "moyle", "NSL_FLOW": "nsl"}
    return h.rename(columns={**k, "SETTLEMENT_PERIOD": "sp"}).drop_duplicates(["d", "sp"]).set_index(["d", "sp"])[list(k.values())].sort_index()


KIND = {"CCGT": "gas", "OCGT": "gas", "ENGINE": "gas", "COAL": "coal", "BIOMASS": "bio", "NUCLEAR": "nuc", "PS": "ps", "BATTERY": "bat"}


def kinds():
    u = pd.read_csv(zones.HERE.parent / "plant-profiles" / "units.csv")
    k = dict(zip(u.u, u.kind.map(KIND)))
    k.update({x: "wind" for x in zones.WIND})
    for us in zones.OTHER.values():
        k.update({x: "hyd" for x in us.split() if x not in k})
    return k


def actions():
    """Accepted volumes and payments: by zone and type for bids, by type for offers. Payments are positive when the generator is paid."""
    z, k, rows, units = zones.unit_zone(), kinds(), [], []
    for f in sorted(glob.glob(str(DATA / "actions" / "*.parquet"))):
        a = pd.read_parquet(f)
        a["z"], a["k"] = a.u.map(z).fillna(6).astype(int), a.u.map(k)
        a.loc[a.k.isna(), "k"] = np.where(a.u[a.k.isna()].str.startswith("I_"), "link", "oth")
        b = a[a.bid_mwh.notna() | a.bid_gbp.notna()]
        rows.append(pd.concat([
            (-b.groupby(["d", "sp", "z", "k"]).bid_mwh.sum()).unstack([2, 3]).pipe(lambda x: x.set_axis([f"dn_{i}_{j}" for i, j in x.columns], axis=1)),
            b.groupby(["d", "sp", "z", "k"]).bid_gbp.sum().unstack([2, 3]).pipe(lambda x: x.set_axis([f"dng_{i}_{j}" for i, j in x.columns], axis=1)),
            a.groupby(["d", "sp", "k"]).offer_mwh.sum().unstack().add_prefix("up_"), a.groupby(["d", "sp", "k"]).offer_gbp.sum().unstack().add_prefix("upg_")], axis=1))
        units.append(a.assign(m=a.d.str[:7]).groupby(["m", "u", "z", "k"])[["bid_mwh", "bid_gbp", "offer_mwh", "offer_gbp"]].sum().reset_index())
    pd.concat(units).to_parquet(DATA / "units.parquet")
    return pd.concat(rows).fillna(0).sort_index()


def declared():
    """Declared output (before network actions) by zone and type, MW."""
    z, k, out = zones.unit_zone(), kinds(), []
    for f in sorted(glob.glob(str(DATA / "pn" / "*.parquet"))):
        a = pd.read_parquet(f)
        panel = DATA / "panel" / f.split("/")[-1]
        if panel.exists():
            p = pd.read_parquet(panel, columns=["u", "d", "sp", "pn"]).rename(columns={"pn": "mw"})
            a = pd.concat([a, p[~p.u.isin(set(a.u)) & p.u.isin(z)]])
        a["z"], a["k"] = a.u.map(z).fillna(6).astype(int), a.u.map(k)
        g = a.groupby(["d", "sp", "z", "k"]).mw.sum().unstack([2, 3])
        out.append(g.set_axis([f"pn_{i}_{j}" for i, j in g.columns], axis=1))
    x = pd.concat(out).sort_index()
    return x[~x.index.duplicated(keep="last")].fillna(0)


def main():
    t = limits().join(demand(), how="outer").join(actions(), how="left").join(declared(), how="left").sort_index()
    t = t[t.index.get_level_values(0) >= "2021-04-01"]
    t.astype("float32").to_parquet(DATA / "table.parquet")
    c = costs()
    c.to_parquet(DATA / "days.parquet")
    print(t.shape, t.index[0], t.index[-1], c.index[-1])


if __name__ == "__main__":
    main()
