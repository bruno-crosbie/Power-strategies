"""Data for docs/network and the half-hourly file for other models.

  python export.py
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

import model as M
import study as S
import values as V
import zones
from build import kinds
from fetch import DATA, neso_csv
from zones import HERE

OUT = HERE.parent / "docs" / "network" / "data"
R = lambda n: json.loads((HERE / "results" / n).read_text())
DAYS = {"2026-09-19": "Most wind switched off", "2026-11-26": "Highest cost", "2026-10-14": "Windy autumn day", "2026-07-20": "Calm summer day"}


def b64(a, t="<i2"):
    return base64.b64encode(np.asarray(a, dtype=float).round().astype(t).tobytes()).decode()


def split(t):
    """Daily cost by part, scaled to NESO's published thermal cost for the year."""
    cols = [c.split("_") for c in t if c.startswith("dng_")]
    g = t.groupby(level=0)
    d = S.daily(t)
    d["wind_pay"] = sum(g[f"dng_{z}_{k}"].sum() for _, z, k in cols if int(z) <= 3 and k == "wind")
    d["other_pay"] = d.pay - d.wind_pay
    d["repl"] = d.mwh * d.pg
    ups = [c for c in t if c.startswith("up_")]
    d["gas_share"] = g.up_gas.sum() / g[ups].sum().sum(axis=1)
    d["gas_on"] = d.mwh * d.gas_share
    return d


def farms(u):
    z, k, out = zones.farm_zone(), kinds(), []
    dec = pd.read_parquet(DATA / "who_test.parquet").declared
    w = u[(u.m.str[:4].isin(["2023", "2024", "2025", "2026"])) & (u.k == "wind")].assign(farm=lambda x: x.u.map(zones.WIND), y=lambda x: x.m.str[:4])
    g = w.groupby(["farm", "y"])[["bid_mwh", "bid_gbp"]].sum()
    for n, (la, lo, us) in zones.ALL.items():
        if n in g.index.get_level_values(0):
            q = g.loc[n]
            d = float(dec.reindex(us.split()).sum())
            off = {y: round(-q.bid_mwh.get(y, 0)) for y in ("2023", "2024", "2025", "2026")}
            out.append({"n": n, "lat": la, "lon": lo, "z": z[n], "off": off, "paid": round(float(q.bid_gbp.get("2026", 0))), "declared": round(d)})
    return sorted(out, key=lambda r: -r["off"]["2026"])


def replay(t):
    out = []
    z, k = zones.farm_zone(), None
    for d, name in DAYS.items():
        x = t.loc[d]
        pn, ac = pd.read_parquet(DATA / "pn" / f"{d[:7]}.parquet"), pd.read_parquet(DATA / "actions" / f"{d[:7]}.parquet")
        pn, ac = pn[pn.d == d].assign(f=lambda q: q.u.map(zones.WIND)), ac[ac.d == d].assign(f=lambda q: q.u.map(zones.WIND))
        p = pn.groupby(["f", "sp"]).mw.sum().unstack().reindex(columns=range(1, 49)).fillna(0)
        o = (-2 * ac.groupby(["f", "sp"]).bid_mwh.sum()).unstack().reindex(columns=range(1, 49)).fillna(0)
        big = [f for f in p.index if p.loc[f].max() > 5 and z.get(f, 6) <= 3]
        out.append({"d": d, "name": name, "flow": {b: x["flow_" + b].round().tolist() for b in M.BOUNDS}, "lim": {b: x["lim_" + b].round().tolist() for b in M.BOUNDS},
                    "off": [x[f"D{i}"].round().tolist() for i in range(4)], "wind_off": x.wind_off.round().tolist(), "gas_on": (2 * x.up_gas).round().tolist(),
                    "farms": {f: [p.loc[f].round().astype(int).tolist(), o.loc[f].clip(lower=0).round().astype(int).tolist() if f in o.index else [0] * 48] for f in big}})
    return out


def whatif(t, vals):
    out = {}
    for y in (2025, 2026):
        x, _ = V.year(t, y)
        p = {k: vals[str(y)][k] for k in ("slope", "margin", "sigma")}
        c, d = V.cost_per_mwh(x)
        x = x[(x.index.get_level_values(1) % 2) == 1]                  # one half-hour in each hour
        day = x.index.get_level_values(0)
        k = d.thermal_gbp.sum() / (d.pay + d.mwh * d.pg).sum()
        pay = d.pay.rolling(7, min_periods=1, center=True).sum() / d.mwh.rolling(7, min_periods=1, center=True).sum()
        ex = []
        for i, b in enumerate(M.BOUNDS):
            e = p["slope"] * (x["flow_" + b] - x["lim_" + b]) + p["margin"][i]
            ex.append(b64(e.where(x["lim_" + b] < 9999).fillna(-20000).clip(-20000, 20000)))
        shape = {n: x[[f"pn_{z}_wind" for z in zz]].sum(axis=1) for n, zz in (("north", (0, 1)), ("south", (3,)))}
        shape = {n: b64(1000 * (s / s.quantile(.995)).clip(0, 1)) for n, s in shape.items()}
        out[y] = {"n": len(x), "ex": ex, "slope": p["slope"], "sigma": p["sigma"], "shape": shape, "pay": b64(10 * (pay * k).reindex(day).fillna(0)), "pg": b64(10 * (d.pg * k).reindex(day).ffill()),
                  "month": b64(day.str[5:7].astype(int), "<i1"), "mwh": vals[str(y)]["mwh"], "gbp": vals[str(y)]["gbp"], "days": vals[str(y)]["days"]}
    return out


def main():
    t, u, vals = S.load(), pd.read_parquet(DATA / "units.parquet"), R("values.json")
    d = split(t)
    c = pd.read_parquet(DATA / "days.parquet")
    d["y"] = d.index.str[:4]
    ok = d[d.thermal_gbp.notna() & d.pg.notna()]
    yr = {}
    for y, g in ok.groupby("y"):
        k = g.thermal_gbp.sum() / (g.pay + g.repl).sum()
        yr[y] = {"days": len(g), "thermal": g.thermal_gbp.sum(), "wind_pay": k * g.wind_pay.sum(), "other_pay": k * g.other_pay.sum(), "repl": k * g.repl.sum(), "mwh": g.mwh.sum(), "wind_mwh": g.wind_mwh.sum(),
                 "gas_on": g.gas_on.sum(), "pg": g.repl.sum() / g.mwh.sum(), "scale": k}
    cm = c.groupby(c.index.str[:7])[["thermal_gbp", "voltage_gbp", "inertia_gbp", "loss_gbp"]].sum() / 1e6
    # wind reductions back to April 2018 from NESO's own list
    b = neso_csv("wind-bmu-boa-volumes")
    b["m"] = pd.to_datetime(b.Date, format="mixed").dt.strftime("%Y-%m")
    wm = (-b.groupby("m").BOA_Volume.sum() / 2e3).round(1)
    h = t[t.index.get_level_values(0).str[:4] == "2026"]
    h = h[h.up_gas.notna()]
    heat = h.wind_off.groupby([h.index.get_level_values(0).str[5:7].astype(int), (h.index.get_level_values(1) - 1) // 2]).mean().unstack().round().reindex(columns=range(24))
    q = h.assign(w=h[[f"pn_{z}_wind" for z in range(4)]].sum(axis=1))
    curve = q.groupby((q.w // 1000).clip(upper=11)).agg(w=("w", "mean"), off=("wind_off", "mean"), n=("w", "size"))
    dl = pd.read_parquet(DATA / "daily_test.parquet")
    dv = pd.read_parquet(DATA / "daily_dev.parquet")
    dd = pd.concat([dv, dl])
    ol = pd.read_parquet(DATA / "outlook_test.parquet")
    nf = pd.DataFrame(vals["neso_forecast"])
    pm = lambda s: pd.to_datetime(s, format="%b-%y").dt.strftime("%Y-%m")
    nf["model"], nf["month"] = pm(nf.model), pm(nf.month)
    act = c[["thermal_gbp", "voltage_gbp"]].sum(axis=1).groupby(c.index.str[:7]).sum() / 1e6
    cmp = []
    for m in sorted(nf.month.unique()):
        prior = nf[(nf.month == m) & (nf.model < m)].sort_values("model")
        if m <= "2026-11" and len(prior):
            cmp.append({"m": m, "neso_first": float(prior.gbp.iloc[0]), "neso_last": float(prior.gbp.iloc[-1]), "act": round(float(act[m]), 1)})
    decl = pd.read_json(HERE / "results" / "declared.json")
    top = d.dropna(subset=["thermal_gbp"]).nlargest(10, "thermal_gbp")
    j = {"made": "2026-12-31", "last": str(ok.index[-1]), "years": yr, "months": {"m": cm.index.tolist(), **{k[:-4]: cm[k].round(1).tolist() for k in cm}}, "wind_months": {"m": wm.index.tolist(), "gwh": wm.tolist()},
         "farms": farms(u), "heat": heat.values.tolist(), "curve": {k: curve[k].round().tolist() for k in curve}, "zones": zones.ZONES, "values": {y: vals[y] for y in ("2024", "2025", "2026")}, "future": vals["future"],
         "neso_next": nf[nf.model == nf.model.max()][["month", "gbp", "mwh"]].values.tolist(), "neso_check": cmp, "score": {"dev": R("score_dev.json"), "test": R("score_test.json")}, "who": {"dev": R("who_dev.json"), "test": R("who_test.json")},
         "outlook": {"dev": R("outlook_dev.json"), "test": R("outlook_test.json")}, "declared": {str(y): round(float((g.ratio * g.off_mwh).sum() / g.off_mwh.sum()), 3) for y, g in decl.groupby("year")},
         "daily": {"d": dd.index.tolist(), "act": dd.act.round().tolist(), "fc": dd.tree.round().tolist(), "cact": (dd.c_act / 1e6).round(2).tolist(), "cfc": (dd.c_tree / 1e6).round(2).tolist()},
         "outlook_daily": {int(l): {"act": g.act.round().tolist(), "fc": g.outlook.round().tolist()} for l, g in ol.groupby("lead") if l in (1, 3, 6)},
         "top": [{"d": i, "gbp": r.thermal_gbp, "mwh": r.wind_mwh, "pg": r.pg} for i, r in top.iterrows()]}
    OUT.mkdir(parents=True, exist_ok=True)
    txt = lambda o: json.dumps(json.loads(pd.io.json.ujson_dumps(o, double_precision=4)), separators=(",", ":"))
    (OUT / "summary.json").write_text(txt(j))
    (OUT / "replay.json").write_text(txt(replay(t)))
    (OUT / "whatif.json").write_text(json.dumps(whatif(t, vals), separators=(",", ":"), default=float))
    print(json.dumps(yr, indent=0, default=float)[:1800], cmp, j["declared"])
    share = os.environ.get("NETWORK_SHARE")
    if share:                                                          # half-hourly file for the joined power and gas model
        x = pd.DataFrame(index=t.index)
        for b in M.BOUNDS:
            x["flow_" + b], x["limit_" + b] = t["flow_" + b], t["lim_" + b]
        x["scot_wind_off_mw"], x["scot_all_off_mw"], x["gas_accepted_on_mw"] = t.wind_off, t.D3, 2 * t.up_gas
        x.loc[t.up_gas.isna(), ["scot_wind_off_mw", "scot_all_off_mw"]] = float("nan")                      # not known yet
        x["gas_on_for_network_mw_est"] = t.D3 * d.gas_share.reindex(t.index.get_level_values(0)).to_numpy()
        fc = pd.concat([pd.read_parquet(DATA / f"pred_{g}.parquet") for g in ("dev", "test")]).tree
        x["forecast_off_mw"] = fc.reindex(x.index)
        day = pd.to_datetime(x.index.get_level_values(0))
        x["flow_limit_forecast_known_at"] = (day - pd.Timedelta(hours=7)).tz_localize("Europe/London")   # 17:00 the day before
        x["actions_known_at"] = (day + pd.Timedelta(days=2)).tz_localize("Europe/London")
        Path(share).mkdir(parents=True, exist_ok=True)
        x[x.scot_all_off_mw.notna() | x.flow_B6.notna()].reset_index().to_parquet(Path(share) / "half_hours.parquet", index=False)
        k = kinds()
        pd.DataFrame([(a, z, zones.ZONES[z], k.get(a, "")) for a, z in sorted(zones.unit_zone().items())], columns=["unit", "zone", "zone_name", "type"]).to_csv(Path(share) / "unit_zones.csv", index=False)


if __name__ == "__main__":
    main()
