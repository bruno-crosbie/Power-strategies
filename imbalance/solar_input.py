"""Study: does the live solar estimate help the retained imbalance model (linear_niv)?

  python solar_input.py download     Sheffield Solar PV_Live and NESO's as-issued solar forecasts (2024-2026)
  python solar_input.py              score every version on the validation period only (Jul-Dec 2025)
  python solar_input.py test         run the one chosen version once on Jan-Nov 2026

Solar error = PV_Live output minus NESO's forecast as it stood 90 minutes before each half-hour. The model sees only half-hours
that had ended at least 30 minutes before its decision, as for every other input.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests

import features
import harness
from config import DATA, DECISION_LEAD, RESULTS, TRAIN_END, VALID_END
from variants import linear_niv

PV = "https://api.pvlive.uk/pvlive/api/v4/gsp/0"
RAW = DATA.parent.parent / "solar-check" / "data"        # yearly NESO archives, downloaded by solar-check/data.py


def forecasts_2026():
    """NESO serves the current year as a database table, so it is read five days at a time."""
    api = "https://api.neso.energy/api/3/action"
    res = requests.get(f"{api}/package_show", params={"id": "embedded-wind-and-solar-forecasts"}, timeout=60).json()["result"]["resources"]
    rid = next(x["id"] for x in res if x["name"].endswith("Archive 2026"))

    def chunk(a):
        q = (f'SELECT "DATE_GMT","TIME_GMT","EMBEDDED_SOLAR_FORECAST","EMBEDDED_SOLAR_CAPACITY","Forecast_Datetime" FROM "{rid}" '
             f"WHERE \"Forecast_Datetime\">='{a:%Y-%m-%d}' AND \"Forecast_Datetime\"<'{a + pd.Timedelta(days=5):%Y-%m-%d}' "
             f'AND "DATE_GMT"<"Forecast_Datetime"+INTERVAL \'40 hours\'')
        r = requests.get(f"{api}/datastore_search_sql", params={"sql": q}, timeout=110); r.raise_for_status()
        got = r.json()["result"]["records"]
        assert len(got) < 32000, "row limit reached"
        return pd.DataFrame(got)

    with ThreadPoolExecutor(4) as ex:
        pd.concat(ex.map(chunk, pd.date_range("2026-01-01", "2026-12-01", freq="5D"))).to_csv(RAW / "embedded_2026.csv", index=False)


def download():
    if not (RAW / "embedded_2026.csv").exists():
        forecasts_2026()
    rows = []
    for y in (2024, 2025, 2026):
        r = requests.get(PV, params={"start": f"{y}-01-01T00:30:00Z", "end": f"{y + 1}-01-01T00:00:00Z",
                                     "extra_fields": "installedcapacity_mwp,updated_gmt"}, timeout=120)
        r.raise_for_status(); rows += r.json()["data"]
    p = pd.DataFrame(rows, columns=["gsp", "end", "pv", "pv_cap", "updated"])
    p["start"] = pd.to_datetime(p.end, utc=True) - pd.Timedelta(minutes=30)      # PV_Live stamps the end of the half-hour
    p.drop_duplicates("start").to_parquet(DATA / "pvlive.parquet")
    keep = []
    use = ["DATE_GMT", "TIME_GMT", "EMBEDDED_SOLAR_FORECAST", "EMBEDDED_SOLAR_CAPACITY", "Forecast_Datetime"]
    for y in (2024, 2025, 2026):
        for c in pd.read_csv(RAW / f"embedded_{y}.csv", usecols=use, dtype=str, chunksize=2_000_000):
            c = c[c.EMBEDDED_SOLAR_FORECAST.notna()]
            t = pd.to_datetime(c.DATE_GMT.str[:10] + " " + c.TIME_GMT.str[:5], utc=True) - pd.Timedelta(minutes=30)
            i = pd.to_datetime(c.Forecast_Datetime.str[:19], utc=True); lead = t - i
            ok = (lead >= DECISION_LEAD) & (lead < pd.Timedelta(hours=40))
            keep.append(pd.DataFrame({"target": t, "publish": i, "value": c.EMBEDDED_SOLAR_FORECAST.astype(float), "cap": c.EMBEDDED_SOLAR_CAPACITY.astype(float)})[ok])
    pd.concat(keep).to_parquet(DATA / "solar_forecasts.parquet")


def inputs(starts, f, p):
    """The solar inputs for a run of consecutive half-hours, from forecasts `f` (target, publish, value, cap) and output `p`."""
    starts = starts.reset_index(drop=True)
    T = starts - DECISION_LEAD
    day = starts.dt.tz_convert("Europe/London").dt.normalize().dt.tz_convert("UTC") - pd.Timedelta(hours=14)
    now = features._asof(f[["target", "publish", "value"]], starts, T)
    cap = features._asof(f[["target", "publish", "cap"]].rename(columns={"cap": "value"}), starts, T)
    da = features._asof(f[["target", "publish", "value"]], starts, day)
    x = pd.DataFrame({"start": starts}).merge(p[["start", "pv", "pv_cap"]], on="start", how="left")
    err = pd.Series(x.pv.to_numpy() / x.pv_cap.to_numpy() * cap - now)              # on the capacity NESO used that day
    k = features.KNOWN_LAG
    return pd.DataFrame({"start": starts, "solar_err_last": err.shift(k), "solar_err_mean_2h": err.shift(k).rolling(4, min_periods=2).mean(),
                         "solar_fc": now, "solar_rev": now - da})


def clean(df):
    """SIP equal to MID leaves float noise in the gap, which would otherwise be trained on as a real gap."""
    return df.assign(spread=df.spread.where(df.spread.abs() > 1e-6, 0.0))


def table():
    df = clean(features.load())
    f = pd.read_parquet(DATA / "solar_forecasts.parquet"); p = pd.read_parquet(DATA / "pvlive.parquet")
    s = inputs(df.start, f, p)
    return df.assign(**{c: s[c].to_numpy() for c in s.columns if c != "start"})


EXTRA = {"unchanged": [], "+ solar forecast only": ["solar_fc"], "+ solar revision only": ["solar_rev"],
         "+ solar error": ["solar_err_mean_2h"], "+ solar error and forecast": ["solar_err_mean_2h", "solar_rev", "solar_fc"],
         "solar replaces demand error": None}

CHOSEN = "+ solar error and forecast"


def make(extra):
    base = list(BASE0)
    if extra is None:
        base.remove("demand_err_mean_2h"); extra = ["solar_err_mean_2h"]
    linear_niv.BASE = base + extra
    return linear_niv.make()


BASE0 = list(linear_niv.BASE)

if __name__ == "__main__":
    if "download" in sys.argv:
        download(); sys.exit()
    df = table()
    if "test" in sys.argv:
        # Chosen on validation. Adopt only if it adds profit after extra slippage and the daily gain has t >= 2.
        a, b = (harness.walk_forward(make(EXTRA[k]), df, "test") for k in ("unchanged", CHOSEN))
        res = {"unchanged": harness.metrics(a), CHOSEN: harness.metrics(b)}
        g = b.groupby(b.start.dt.date).pnl.sum() - a.groupby(a.start.dt.date).pnl.sum()
        res["gain"] = {"gbp": round(float(g.sum())), "t": round(float(g.mean() / g.std() * len(g) ** 0.5), 2),
                       "by_month": b.groupby(b.start.dt.strftime("%Y-%m")).pnl.sum().sub(a.groupby(a.start.dt.strftime("%Y-%m")).pnl.sum()).round().to_dict()}
        (RESULTS / "solar_input_test.json").write_text(json.dumps(res, indent=1))
        for k, m in res.items():
            print(k, m)
        sys.exit()
    v = df[(df.start >= TRAIN_END) & (df.start < VALID_END)]
    print("coverage", v[["solar_err_mean_2h", "solar_fc", "solar_rev"]].notna().mean().round(3).to_dict())
    day = v[v.solar_fc > 200]
    print("daylight corr: solar error vs demand error", round(day.solar_err_mean_2h.corr(day.demand_err_mean_2h), 3),
          "| vs NIV", round(day.solar_err_mean_2h.corr(day.niv), 3), "| demand error vs NIV", round(day.demand_err_mean_2h.corr(day.niv), 3))
    out, daily = {}, {}
    for name, extra in EXTRA.items():
        t = harness.walk_forward(make(extra), df, "valid")
        m = harness.metrics(t); out[name] = m
        daily[name] = t.groupby(t.start.dt.date).pnl.sum()
        d = daily[name] - daily["unchanged"]
        m["gain_t"] = round(float(d.mean() / d.std() * len(d) ** 0.5), 2) if d.std() > 0 else None
        sun = t[t.solar_fc > 200]
        m["daylight_pnl_gbp"] = round(float(sun.pnl.sum()))
        print(f"{name:30s} P&L £{m['pnl_gbp']:>7,} daylight £{m['daylight_pnl_gbp']:>7,} after extra slippage £{m['pnl_stress_gbp']:>7,} trades {m['trades']} hit {m['hit_rate']} sharpe {m['sharpe']} gain t {m['gain_t']}")
    (RESULTS / "solar_input_valid.json").write_text(json.dumps(out, indent=1))
