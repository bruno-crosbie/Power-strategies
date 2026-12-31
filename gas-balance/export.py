"""Write the data files of the page docs/gas-balance from the table, the test and the winter runs.    python export.py"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import model as m
import study as st
import winter as wn
from build import FIXED
from score import CONT_MAX, LNG_MAX, capability

ROOT = Path(__file__).resolve().parent
DOCS = ROOT.parent / "docs" / "gas-balance" / "data"
MCM = 11.0
N1 = 72                                           # largest single loss, Winter Outlook 2025, mcm a day
OUTSIDE = [c for c in FIXED if c != "norway_langeled"]


def r(x, n=1):
    x = pd.Series(x, dtype=float)
    return [None if not np.isfinite(v) else round(float(v), n) for v in x]


def put(name, d):
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / f"{name}.json").write_text(json.dumps(d, separators=(",", ":"), allow_nan=False))
    print(name, (DOCS / f"{name}.json").stat().st_size)


def responses(t, wind):
    """How each flow answers temperature, wind and a change in the call, in mcm."""
    T, _ = wn.temps()
    ix = t.index
    recent = ix > ix[-1] - pd.Timedelta(days=1100)
    te = T.reindex(ix).interpolate()
    # local demand by temperature: average over the seven days of the week, winter season terms at their mean
    X = pd.DataFrame({"t": te, "t1": te.shift(1), "h1": (te - 4).clip(lower=0), "h2": (te - 10).clip(lower=0), "h3": (te - 14).clip(lower=0), "we": (ix.dayofweek >= 5).astype(float)}, index=ix)
    ok = recent & X.notna().all(axis=1).values & t.ldz.notna().values
    Z = np.column_stack([np.ones(ok.sum()), X[ok]])
    b = np.linalg.lstsq(Z, t.ldz[ok] / MCM, rcond=None)[0]
    g = np.arange(-12, 27)
    heat = b[0] + (b[1] + b[2]) * g + b[3] * np.clip(g - 4, 0, None) + b[4] * np.clip(g - 10, 0, None) + b[5] * np.clip(g - 14, 0, None)
    heat = np.minimum.accumulate(heat)
    s1, c1 = np.sin(2 * np.pi * ix.dayofyear / 365.25), np.cos(2 * np.pi * ix.dayofyear / 365.25)

    def slope(y, days=recent):
        W = pd.DataFrame({"one": 1.0, "wind": wind, "t": te, "s": s1, "c": c1, "we": (ix.dayofweek >= 5).astype(float), "yr": np.arange(len(ix)) / 365}, index=ix)
        k = days & W.notna().all(axis=1).values & y.notna().values
        return np.linalg.lstsq(W[k].values, y[k].values / MCM, rcond=None)[0]
    win = recent & ix.month.isin([10, 11, 12, 1, 2, 3, 4])
    pb, ib = slope(t.power, win), slope(t.moffat_out, win)
    # who answers a change in the call from one day to the next
    d = pd.DataFrame({k: t[k].diff() for k in ("call", "lng", "storage", "continent")})[win].dropna()
    sh = {}
    for nm, z in (("up", d[d.call > 0]), ("down", d[d.call <= 0])):
        v = {k: float((z[k] * z.call).sum() / (z.call ** 2).sum()) for k in ("lng", "storage", "continent")}
        tot = sum(v.values())
        sh[nm] = {"lng": v["lng"] / tot, "storage": v["storage"] / tot, "cont": v["continent"] / tot, "covered": tot}
    return {"heat": {"x0": -12, "step": 1, "y": r(heat, 1)}, "power_gw": -float(pb[1]), "power_c": float(pb[2]), "ireland_gw": -float(ib[1]), "ireland_c": float(ib[2]), "share_up": sh["up"], "share_down": sh["down"]}


def main():
    t = pd.read_parquet(ROOT / "data" / "table.parquet")
    stn = pd.read_parquet(ROOT / "data" / "stations.parquet")
    S = json.load(open(ROOT / "results" / "score.json"))
    W = json.load(open(ROOT / "results" / "winter.json"))
    E = json.load(open(ROOT / "results" / "europe_price.json"))
    fu = m.fuels(t.index)
    wind = fu.WIND
    ons = pd.read_parquet(ROOT / "data" / "raw" / "sap.parquet").set_index("day").v.reindex(t.index)                     # ONS price: open licence
    T, _ = wn.temps()
    temp = T.reindex(t.index)
    met = t[t.call.notna() & t.lng.notna()]
    last = met.index[-1]
    f = lambda c: t[c] / MCM
    outside = t[OUTSIDE].sum(axis=1, min_count=4) / MCM

    # ---------------------------------------------------------------- what if
    K = responses(t, wind)
    K.update(lng_max=LNG_MAX / MCM, cont_max=CONT_MAX / MCM, inject_max=float(t.injection.quantile(.995) / MCM), tank_heel=1000 / MCM, power_max=float(t.power.max() / MCM), n1=N1, gas_pct=E["all"]["surprise"]["surprise"][0])
    miss = lambda d: any(pd.isna(x) for x in (t.lng_stock[d], t.storage_stock[d], wind[d], temp[d], t.ldz[d], t.fixed[d], t.continent[d]))
    pick = [(d, 0, None, None) for d in met.index[-60:] if not miss(d)]
    cap = capability(t)
    named, used = [], set()
    for y in range(2022, last.year + 1):
        w = met[f"{y - 1}-10-01":f"{y}-04-30"]
        if len(w) > 60:
            d = w.demand.idxmax()
            named.append((d, 1, f"Highest demand, winter {y - 1}/{str(y)[2:]}", f"Metered flows. Highest total demand of winter {y - 1}/{str(y)[2:]}."))
    d = (met.call / cap).idxmax()
    named.append((d, 1, "Tightest day", "Metered flows. The day when LNG, storage and the continent were closest to their limits."))
    d = met.continent.idxmin()
    named.append((d, 1, "Most gas sent to Europe", "Metered flows. The day with the largest flow to Belgium and the Netherlands."))
    days = []
    for d, g, n, why in pick + named:
        if miss(d) or (g and d in used):
            continue
        used.add(d) if g else None
        days.append({k: v for k, v in {"d": f"{d:%F}", "g": g, "n": n, "why": why, "temp": round(float(temp[d]), 1), "wind": round(float(wind[d]), 1), "ldz": round(float(t.ldz[d] / MCM), 1), "power": round(float(t.power[d] / MCM), 1),
                                              "industry": round(float(t.industry[d] / MCM), 1), "ireland": round(float((t.moffat_out[d] - np.nan_to_num(t.moffat_in[d])) / MCM), 1), "norway": round(float(t.norway_langeled[d] / MCM), 1),
                                              "fields": round(float(outside[d]), 1), "lng": round(float(t.lng[d] / MCM), 1), "storage": round(float(t.storage[d] / MCM), 1), "cont": round(float(t.continent[d] / MCM), 1),
                                              "tank": round(float(t.lng_stock[d] / MCM)), "stock": round(float(t.storage_stock[d] / MCM)), "dl": round(float(t.storage_deliverability[d] / MCM), 1), "gas": round(float(ons[:d].dropna().iloc[-1]), 1), "gd": None if not pd.isna(ons[d]) else f"{ons[:d].last_valid_index():%F}",
                                              "split": {"st_fergus": round(float(t.st_fergus[d] / MCM / outside[d]), 3), "milford": round(float((t.lng_south_hook[d] + t.lng_dragon[d]) / max(t.lng[d], 1)), 3)}}.items() if v is not None})
    put("whatif", {"k": K, "days": days})

    # ---------------------------------------------------------------- history
    h = t[:last]
    yr = h.index.year + (h.index.month >= 10)
    rows = [("ldz", "Homes and businesses"), ("power", "Power stations"), ("industry", "Large industry"), ("ireland", "To Ireland"), ("export", "To Belgium and Netherlands"), ("fields", "Other UK and Norwegian fields"),
            ("norway", "Norway (Langeled)"), ("lng", "LNG"), ("import", "From Belgium and Netherlands"), ("draw", "Out of storage"), ("inject", "Into storage")]
    A = pd.DataFrame({"ldz": h.ldz, "power": h.power, "industry": h.industry, "ireland": h.moffat_out - h.moffat_in.fillna(0), "export": h.iuk_out + h.bbl_out, "fields": h[OUTSIDE].sum(axis=1), "norway": h.norway_langeled, "lng": h.lng,
                      "import": h.iuk_in + h.bbl_in, "draw": h.withdrawal, "inject": h.injection}) / MCM / 1000
    ys = []
    for y, g in A.groupby(yr):
        if len(g) > 80:
            full = len(g) >= 360
            ys.append({"name": f"{y - 1}/{str(y)[2:]}" + ("" if full else f"<br>{len(g)} days"), **{k: round(float(g[k].mean() * len(g)), 2) for k in A}})
    name = stn.columns
    y1, y0 = stn[last - pd.Timedelta(days=364):last] / MCM, stn[last - pd.Timedelta(days=729):last - pd.Timedelta(days=365)] / MCM
    tot = y1.sum().sum()
    PRETTY = {"DamheadCreek": "Damhead Creek", "GtYarmouth": "Great Yarmouth", "KingsLynn": "King's Lynn", "LtBarford": "Little Barford", "Peterboro": "Peterborough", "RyeHouse": "Rye House", "SeabankB": "Seabank B", "Stallingbor1": "South Humber Bank 1", "Stallingbor2": "South Humber Bank 2",
              "SuttonBridge": "Sutton Bridge", "ThorntonCurt": "Killingholme (Thornton Curtis)", "WestBurtonPS": "West Burton B", "Keadby2": "Keadby 2", "Spalding2": "Spalding expansion", "PalmPaper": "Palm Paper", "BlackBridge": "Pembroke (Blackbridge)", "BurtonPoint": "Connah's Quay (Burton Point)",
              "BaglanBay": "Baglan Bay", "KeadbyB": "Keadby B", "Teesside NSMP": "Teesside NSMP", "Gowkhall": "Drax area (Gowkhall)", "EppingGreen": "Enfield (Epping Green)"}
    sl = [{"n": PRETTY.get(k, k), "y1": round(float(y1[k].sum())), "share": round(float(y1[k].sum() / tot), 4), "y0": round(float(y0[k].sum())), "max": round(float(y1[k].max()), 1), "days": int((y1[k] > 0.05).sum())} for k in y1.sum().sort_values(ascending=False).index if y1[k].sum() > 1]
    b = A.groupby(yr).sum()
    top5 = sum(s["share"] for s in sl[:5])
    put("history", {"start": f"{h.index[0]:%F}", "n": len(h), "ldz": r(f("ldz")[:last], 0), "power": r(f("power")[:last], 0), "industry": r(f("industry")[:last], 0), "ireland": r((t.moffat_out - t.moffat_in.fillna(0))[:last] / MCM, 0),
                    "fields": r(outside[:last], 0), "norway": r(f("norway_langeled")[:last], 0), "lng": r(f("lng")[:last], 0), "storage": r(f("storage")[:last], 0), "cont": r(f("continent")[:last], 0), "temp": r(temp[:last], 1), "wind": r(wind[:last], 1),
                    "years": ys, "rows": rows, "stations": sl, "lede": TEXT(t, last, ys)["history"],
                    "station_note": f"Metered gas at stations joined directly to the main network. Stations fed by local networks are counted with homes and businesses. The five largest took {100 * top5:.0f}% in the last 12 months."})

    # ---------------------------------------------------------------- stocks
    s = t.storage_stock / MCM
    Y = []
    for y in range(2022, last.year + 2):
        g = s[f"{y - 1}-10-01":f"{y}-09-30"]
        if g.notna().sum() > 60:
            g = g[:g.last_valid_index()]
            off = (g.index[0] - pd.Timestamp(y - 1, 10, 1)).days
            Y.append({"n": f"{y - 1}/{str(y)[2:]}", "y": [None] * off + r(g, 0)})
    now = t.storage_stock.last_valid_index()
    a = t[now - pd.Timedelta(days=364):now]
    FLOW = {"aldbrough": "Aldbrough", "hatfield_moor": "HatfieldMoor", "hill_top": "HillTop", "hole_house_farm": "HoleHouseFarm", "holford": "Holford", "hornsea": "Hornsea", "humbly_grove": "HumblyGrove", "rough": "Rough", "stublach": "Stublach"}
    c, w = __import__("build").wide()
    idn = dict(zip(c.name, c.id))
    DEL = {"aldbrough": 2455, "hatfield_moor": 2453, "hill_top": 2457, "hole_house_farm": 2454, "holford": 2456, "hornsea": 2450, "humbly_grove": 2449, "rough": 2452, "stublach": 2458, "isle_of_grain": 2451, "south_hook": 2459, "dragon": 2460}
    sites = []
    for k in ["stublach", "hornsea", "aldbrough", "holford", "humbly_grove", "hatfield_moor", "hill_top", "hole_house_farm", "rough", "isle_of_grain", "south_hook", "dragon"]:
        q = a["stock_" + k] / MCM
        out = a[{"isle_of_grain": "lng_grain", "south_hook": "lng_south_hook", "dragon": "lng_dragon"}[k]] if k not in FLOW else w[idn[f"System Entry Energy, {FLOW[k]}, D+1"]].reindex(a.index) / 1e6
        rate = float(w[f"PUBOBJ{DEL[k]}"].reindex(a.index).dropna().iloc[-1]) / 1e6 / MCM
        nm = k.replace("_", " ").title().replace("Of", "of") + (" (LNG)" if k not in FLOW else "")
        sites.append({"n": nm, "now": round(float(q.dropna().iloc[-1])), "max": round(float(q.max())), "rate": round(rate, 1), "out": round(float(out.sum() / MCM))})
    put("stocks", {"years": Y, "tanks": {"start": f"{a.index[0]:%F}", "sh": r(a.stock_south_hook / MCM, 0), "dr": r(a.stock_dragon / MCM, 0), "gr": r(a.stock_isle_of_grain / MCM, 0)}, "sites": sites, "lede": TEXT(t, last, ys)["stocks"]})

    # ---------------------------------------------------------------- winter
    g = lambda q: {k: r(np.array(v) / MCM, 0) for k, v in q.items()}
    n = W["now"]
    SHORT = {"langeled": "Langeled out", "cargoes": "Fewer cargoes", "cold": "2 °C colder", "continent": "No continent", "all": "Cold, no imports"}
    cases = {k: {**v, "short": SHORT[k], "stock": g(v["stock"]), "peak_demand": r(np.array(v["peak_demand"]) / MCM, 0)} for k, v in W["cases"].items()}
    for v in cases.values():
        v.pop("days")
    by = {k: {q: (x if q == "tight" else round(x / MCM)) for q, x in v.items()} for k, v in n["by_year"].items()}
    lab = {k: f"{int(k) - 1}/{k[2:]}" for k in by}
    chk = [{"winter": k["winter"], "days": k["days"], "stock": g(k["stock"]), "actual": r(np.array([np.nan if v is None else v for v in k["actual"]]) / MCM, 0),
            "note": f"{100 * k['inside_90']:.0f}% of days inside the 9 in 10 range."} for k in W["check"]]
    pct = lambda v: "0%" if v == 0 else f"{100 * v:.1f}%" if v < .1 else f"{100 * v:.0f}%"
    worst = min(by, key=lambda k: by[k]["low_margin"])
    put("winter", {"now": {**n, "stock": g(n["stock"]), "demand": g(n["demand"]), "margin": g(n["margin"]), "tank": g(n["tank"]), "by_year": by}, "cases": cases, "check": chk, "n1": N1, "label": lab,
                   "kpis": [{"l": "Chance of a shortage", "v": pct(n["p_short"]), "d": f"of {n['runs']:,} runs to 31 March"}, {"l": "Chance of a tight day", "v": pct(n["p_tight"]), "d": f"spare supply below {N1} mcm"},
                            {"l": "In storage at end of March", "v": f"{n['stock']['p50'][-1] / MCM:,.0f}", "d": f"mcm, 9 in 10 runs {n['stock']['p05'][-1] / MCM:,.0f} to {n['stock']['p95'][-1] / MCM:,.0f}"},
                            {"l": "Highest demand to come", "v": f"{n['peak_demand'][1] / MCM:.0f}", "d": f"mcm, 1 in 20 runs above {n['peak_demand'][2] / MCM:.0f}"}, {"l": "Hardest past weather", "v": lab[worst], "d": f"lowest spare supply {by[worst]['low_margin']}"}],
                   "lede": f"From the stocks held on {pd.Timestamp(W['start']):%-d %B %Y}, the rest of the winter was run {n['runs']:,} times, using the temperatures of {n['years']} past winters moved to today's climate, with outages, calm spells and LNG arrivals drawn from recent years."})

    # ---------------------------------------------------------------- price
    F, A2 = pd.read_parquet(ROOT / "data" / "forecast.parquet"), pd.read_parquet(ROOT / "data" / "actual.parquet")
    nms = [("<−20", "Needed over 20 mcm less than forecast"), ("−20 to −10", "10 to 20 less"), ("−10 to 0", "0 to 10 less"), ("0 to 10", "0 to 10 more"), ("10 to 20", "10 to 20 more"), (">20", "Needed over 20 mcm more than forecast")]
    bins = [{"n": a, "t": b, "k": g[1], "v": g[2]} for (a, b), g in zip(nms, E["all"]["move_by_surprise"])]
    from score import power_price
    allp = power_price().reindex(t.index)
    wk = pd.DataFrame({"gas": ons, "power": allp}).resample("W").mean().dropna()
    put("price", {"bins": bins, "week": {"d": [f"{d:%F}" for d in wk.index], "gas": r(wk.gas, 1), "power": r(wk.power, 1)}, **price_text(S, E)})

    # ---------------------------------------------------------------- test and method
    U = slice(*st.UNSEEN)
    rg = pd.read_parquet(ROOT / "data" / "range.parquet")
    ng = (t.ng_forecast_mcm * t.cv.shift(2)).reindex(F.index)
    PN = [("ldz_", None), ("ndm", "Homes and small firms"), ("dm", "Metered firms on local networks"), ("power", "Power stations"), ("industry", "Large industry"), ("moffat", "Ireland"), ("iuk_out", "To Belgium and Netherlands"), ("injection", "Into storage"),
          ("fixed", "All UK and Norwegian fields"), ("norway_langeled", "Norway (Langeled)"), ("st_fergus", "St Fergus"), ("call", "LNG, storage and continent together"), ("lng", "LNG"), ("storage", "Storage, net"), ("continent", "Continent, net")]
    put("test", {"start": st.UNSEEN[0], "y": r(A2.demand[U] / MCM, 1), "own": r(F.demand[U] / MCM, 1), "ng": r(ng[U] / MCM, 1), "call": r(A2.call[U] / MCM, 1), "callf": r(F.call[U] / MCM, 1), "lo": [0 if v is None else v for v in r(rg.lo[U] / MCM, 1)], "hi": [0 if v is None else v for v in r(rg.hi[U] / MCM, 1)],
                 "parts": [{"n": n_, "mean": round(S["parts"][k]["mean"] / MCM, 1), "model": round(S["parts"][k]["model"] / MCM, 2), "last": round(S["parts"][k]["last"] / MCM, 2)} for k, n_ in PN if n_], **test_text(S)})
    put("method", method_text(S, W))


from text import TEXT, method_text, price_text, test_text  # noqa: E402

if __name__ == "__main__":
    main()
