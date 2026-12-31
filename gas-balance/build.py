"""One row per gas day: every supply source, demand type, stock and price. Energy in GWh, gross.    python build.py"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
G = 1e6                                      # kWh in a GWh

ENTRY = {  # column: entry points (System Entry Energy, <name>, D+1)
    "norway_langeled": ["Easington-Langeled"], "st_fergus": ["STFergus-Mobil", "STFergus-NSMP", "STFergus-Shell"], "teesside": ["Teesside-CATS", "Teesside-PX"],
    "easington_uk": ["Easington-Amethyst", "Easington-Dimlington", "Easington-York", "Rough-Sub"], "bacton_uk": ["Bacton-Perenco", "BactonSeal", "Bacton-Shell"],
    "west_and_other": ["Barrow", "BurtonPoint", "Theddlethorpe", "Saltfleetby", "Murrow", "Glentham Biomethane"],
    "lng_south_hook": ["SouthHook"], "lng_dragon": ["Dragon"], "lng_grain": ["GrainNTS1", "GrainNTS2"],
    "iuk_in": ["BactonInterconnector"], "bbl_in": ["Bacton-BBLInterconnector"], "moffat_in": ["Moffat(Entry)Interconnector"]}
STORES = ["Aldbrough", "HatfieldMoor", "HillTop", "HoleHouseFarm", "Holford", "Hornsea", "HumblyGrove", "Rough", "Stublach", "Avonmouth"]
STOCKS = {"Aldbrough": "PUBOBJ2367", "Hatfield Moor": "PUBOBJ2365", "Hill Top": "PUBOBJ2369", "Hole House Farm": "PUBOBJ2366", "Holford": "PUBOBJ2368", "Hornsea": "PUBOBJ2362",
          "Humbly Grove": "PUBOBJ2361", "Rough": "PUBOBJ2364", "Stublach": "PUBOBJ2370", "South Hook": "PUBOBJ2371", "Dragon": "PUBOBJ2372", "Isle of Grain": "PUBOBJ2363"}
LDZ = ["EA", "EM", "NE", "NO", "NT", "NW", "SC", "SE", "SO", "SW", "WM", "WN", "WS"]
FIXED = ["norway_langeled", "st_fergus", "teesside", "easington_uk", "bacton_uk", "west_and_other"]
LNG = ["lng_south_hook", "lng_dragon", "lng_grain"]


def no_jumps(s, most):
    """Stocks are now and then published as zero or double. A value further from the last good one than can flow in the time is replaced by it, using earlier days only."""
    good, gap, out = np.nan, 0, []
    for v in s.to_numpy(float):
        gap += 1
        if np.isfinite(v) and (not np.isfinite(good) or abs(v - good) <= most * gap):
            good, gap = v, 0
            out.append(v)
        else:
            out.append(good if np.isfinite(v) else np.nan)
    return pd.Series(out, s.index)


def wide():
    c = pd.read_csv(RAW / "catalogue.csv")
    d = pd.read_parquet(RAW / "daily.parquet")
    w = d.pivot(index="day", columns="id", values="value").asfreq("D").reindex(columns=c.id)
    return c, w


def table():
    c, w = wide()
    name = dict(zip(c.name, c.id))
    out = pd.DataFrame(index=w.index)

    def total(names):
        return w.reindex(columns=[name[n] for n in names if n in name]).sum(axis=1, min_count=1) / G
    for col, pts in ENTRY.items():
        out[col] = total([f"System Entry Energy, {p}, D+1" for p in pts])
    out["withdrawal"] = total([f"System Entry Energy, {p}, D+1" for p in STORES])
    for k, i in {"ldz": 1023, "injection": 1024, "power": 1025, "industry": 1026, "exports": 1028}.items():
        out[k] = w[f"PUBOBJ{i}"] / G
    for k, i in {"moffat_out": 1014, "bbl_out": 1589, "iuk_out": 845}.items():
        out[k] = w[f"PUBOBJ{i}"] / G
    out["input"] = w["PUBOBJ636"] / G
    out["demand_mcm"] = w["PUBOB637"]
    for k in ("NDM", "DM"):
        x = w[[name[f"Demand, Actual {k}, LDZ({z}), D+1"] for z in LDZ]] / G
        x.columns = [f"{k.lower()}_{z}" for z in LDZ]
        x = x.where(x > 0.25 * x.rolling(15, center=True, min_periods=5).median())          # a few days are published as zero or as a fraction of a day
        out[k.lower()] = x.sum(axis=1, min_count=13)
        out = out.join(x)
    for z in LDZ:
        out[f"cwv_{z}"] = w[name[f"Composite Weather Variable, Actual, LDZ({z}), D+1"]]
    out["temp"] = w["PUBOBJ506"]
    out["temp_normal"] = w.get("PUBOBJ510")
    out["cwv"], out["cwv_normal"], out["cwv_cold"], out["cwv_warm"] = w["PUBOB2064"], w["PUBOB2061"], w["PUBOB2062"], w["PUBOB2063"]
    out["linepack_open"], out["linepack_close"] = w["PUBOB693"], w["PUBOB694"]
    out["cv"] = (out.ldz / w["PUBOBJ1015"]).clip(10.5, 11.6).ffill()                       # GWh per million cubic metres, about 11
    out["demand"] = out.demand_mcm * out.cv                                                # everything leaving the network, exports and injection included
    out["linepack_change"] = (out.linepack_close - out.linepack_open) * out.cv
    for k, i in STOCKS.items():
        out["stock_" + k.lower().replace(" ", "_")] = w[i] / G
    out["storage_stock"], out["storage_deliverability"], out["storage_space"] = w["PUBOBJ330"] / G, w["PUBOBJ335"] / G, w["PUBOBJ333"] / G
    out["lng_stock"], out["lng_inflow"] = w["PUBOBJ336"] / G, w["PUBOBJ337"] / G
    out["storage_deliverability"] = no_jumps(out.storage_deliverability, 600)
    out["storage_stock"], out["lng_stock"] = no_jumps(out.storage_stock, 1000), no_jumps(out.lng_stock, 3300)      # 91 and 300 million cubic metres a day
    out["sap"] = w["PUBOB603"] * 10                                                        # p/kWh to GBP/MWh
    out["smp_buy"], out["smp_sell"] = w["PUBOB604"] * 10, w["PUBOB605"] * 10
    out["margin_trigger_mcm"] = w["PUBOBJ2056"]
    out["ng_forecast_mcm"] = w["PUBOB690"]
    for k, i in {2: 36, 3: 39, 4: 42, 5: 45}.items():
        out[f"ng_forecast_d{k}_mcm"] = w[f"PUBOB{i}"]
    out["lng"], out["fixed"] = out[LNG].sum(axis=1, min_count=3), out[FIXED].sum(axis=1, min_count=5)
    out["continent"] = out.iuk_in + out.bbl_in - out.iuk_out - out.bbl_out                  # net import from Belgium and the Netherlands
    out["storage"] = out.withdrawal - out.injection                                        # net withdrawal
    out["call"] = out.ldz + out.power + out.industry + out.moffat_out - out.moffat_in - out.fixed     # what LNG, storage, the continent and linepack must cover
    out["unexplained"] = out.fixed + out.lng + out.storage + out.continent + out.moffat_in - out.linepack_change - out.ldz - out.power - out.industry - out.moffat_out
    st = c[c.group.str.contains("NTS Power Station") & ~c.name.str.contains(r"\d\d (?:Main|Boiler|Domestic|HiiROC)")]
    stations = w[st.id] / G
    stations.columns = st.name.str.extract(r"Offtaken, (.+), NTS")[0].values
    return out, stations


if __name__ == "__main__":
    t, s = table()
    t.to_parquet(ROOT / "data" / "table.parquet")
    s.to_parquet(ROOT / "data" / "stations.parquet")
    print(t.shape, t.index.min().date(), t.index.max().date())
    x = t.loc[t.demand.notna()]
    print(x[["demand", "ldz", "ndm", "dm", "power", "industry", "exports", "injection", "fixed", "lng", "continent", "storage", "linepack_change", "unexplained", "call", "sap"]].describe().T.round(1).to_string())
    print("mean absolute unexplained, % of demand:", round(100 * x.unexplained.abs().mean() / x.demand.mean(), 2))
