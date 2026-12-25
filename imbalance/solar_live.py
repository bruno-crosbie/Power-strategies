"""One live step of the solar version of the model, paper traded alongside the current one. Runs straight after live.py.

Same trade, costs, limits and monthly refit as live.py, with the three solar inputs chosen in SOLAR_INPUT.md. It keeps its own
record, results/live_trades_solar.csv, and never touches the current model's.

  python solar_live.py          decide the open half-hour, settle old ones, rebuild the page
  python solar_live.py seed     rewrite solar_history.parquet from the study's downloads (only needed once)

solar_history.parquet holds the solar inputs up to the end of the study, so a fresh machine does not download the archives again.
Later half-hours are added to a copy in data/. A half-hour with no solar forecast is left blank: the backtest had one for almost
every half-hour, and treating a missing forecast as darkness would be a guess.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import requests

import features
import report
import solar_input
from config import DATA, DECISION_LEAD, RESULTS, ROOT, TEST_END
from live import settle
from variants import linear_niv

BOOK = RESULTS / "live_trades_solar.csv"
SEED, CACHE = ROOT / "solar_history.parquet", DATA / "solar_history.parquet"
SOLAR = solar_input.EXTRA[solar_input.CHOSEN]
COLS = ["start", "decided_at", "p_short", "pos", *SOLAR, "sip", "mid", "pnl"]
NESO = "https://api.neso.energy/api/3/action"
FIELDS = '"DATE_GMT","TIME_GMT","EMBEDDED_SOLAR_FORECAST","EMBEDDED_SOLAR_CAPACITY"'


def _vintages(rows, publish):
    """NESO's rows as target, publish, value, cap. TIME_GMT is the end of the half-hour."""
    c = pd.DataFrame(rows)
    if c.empty:
        return pd.DataFrame(columns=["target", "publish", "value", "cap"])
    t = pd.to_datetime(c.DATE_GMT.str[:10] + " " + c.TIME_GMT.str[:5], utc=True) - pd.Timedelta(minutes=30)
    i = pd.to_datetime(c.Forecast_Datetime.str[:19], utc=True) if publish is None else publish
    f = pd.DataFrame({"target": t, "publish": i, "value": c.EMBEDDED_SOLAR_FORECAST.astype(float),
                      "cap": c.EMBEDDED_SOLAR_CAPACITY.astype(float)}).dropna()
    lead = f.target - f.publish
    return f[(lead >= DECISION_LEAD) & (lead < pd.Timedelta(hours=40))]


def forecasts(a, b):
    """Every solar forecast issued from a to b: NESO's yearly archives, plus the forecast it is showing now."""
    res = requests.get(f"{NESO}/package_show", params={"id": "embedded-wind-and-solar-forecasts"}, timeout=60)
    res.raise_for_status()
    res = {x["name"]: x for x in res.json()["result"]["resources"]}
    out = []
    for d in pd.date_range(a, b, freq="5D"):                       # NESO returns at most 32,000 rows a query
        e = min(d + pd.Timedelta(days=5), b)
        for y in sorted({d.year, e.year}):
            r = next((x for n, x in res.items() if n.endswith(f"Archive {y}")), None)
            if r is None:                                          # a new year's archive can appear late
                continue
            q = (f'SELECT {FIELDS},"Forecast_Datetime" FROM "{r["id"]}" WHERE "Forecast_Datetime">=\'{d:%Y-%m-%dT%H:%M:%S}\' '
                 f'AND "Forecast_Datetime"<\'{e:%Y-%m-%dT%H:%M:%S}\' AND "DATE_GMT"<"Forecast_Datetime"+INTERVAL \'40 hours\'')
            g = requests.get(f"{NESO}/datastore_search_sql", params={"sql": q}, timeout=110)
            g.raise_for_status()
            rows = g.json()["result"]["records"]
            assert len(rows) < 32000, "row limit reached"
            out.append(_vintages(rows, None))
    now = res["Embedded Solar and Wind Forecast"]
    g = requests.get(f"{NESO}/datastore_search", params={"resource_id": now["id"], "limit": 1000}, timeout=60)
    g.raise_for_status()
    out.append(_vintages(g.json()["result"]["records"], pd.Timestamp(now["last_modified"], tz="UTC")))
    return pd.concat([x for x in out if len(x)], ignore_index=True)


def output(a, b):
    r = requests.get(solar_input.PV, params={"start": f"{a:%Y-%m-%dT%H:%M:%SZ}", "end": f"{b:%Y-%m-%dT%H:%M:%SZ}",
                                             "extra_fields": "installedcapacity_mwp"}, timeout=120)
    r.raise_for_status()
    p = pd.DataFrame(r.json()["data"], columns=["gsp", "end", "pv", "pv_cap"])
    p["start"] = pd.to_datetime(p.end, utc=True) - pd.Timedelta(minutes=30)          # PV_Live stamps the end of the half-hour
    return p.drop_duplicates("start")


def history(now):
    """Solar inputs for every half-hour since 2024, with the last few days downloaded again."""
    h = pd.read_parquet(CACHE if CACHE.exists() else SEED)
    end = now.floor("30min") + pd.Timedelta(hours=2)
    a = min(h.start.max(), end) - pd.Timedelta(days=2)
    f, p = forecasts(a - pd.Timedelta(days=2), now), output(a - pd.Timedelta(days=1), now)
    new = solar_input.inputs(pd.Series(pd.date_range(a - pd.Timedelta(days=1), end, freq="30min")), f, p)
    new = new.loc[new.start >= a, ["start", *SOLAR]]
    h = pd.concat([h[h.start < a], new], ignore_index=True)
    h.to_parquet(CACHE)
    return h


def main():
    df = solar_input.clean(features.load())                        # live.py has just rebuilt it
    now = pd.Timestamp.now(tz="UTC")
    df = df.merge(history(now), on="start", how="left")
    model = solar_input.make(SOLAR)
    model.fit(df[(df.start < now.floor("D").replace(day=1)) & df.spread.notna()])

    book = pd.read_csv(BOOK, parse_dates=["start", "decided_at"]) if BOOK.exists() else pd.DataFrame(columns=COLS)
    due = df[(df.start - DECISION_LEAD <= now) & (df.start - pd.Timedelta(minutes=60) > now)]
    due = due[~due.start.isin(book.start)]
    if due.solar_fc.isna().any():
        print("::warning::no solar forecast for", ", ".join(map(str, due.start[due.solar_fc.isna()])))
        due = due[due.solar_fc.notna()]
    if len(due):
        new = due[["start"]].join(due[SOLAR].round(1)).reset_index(drop=True)
        new["decided_at"] = now
        new["p_short"] = model.m.predict_proba(linear_niv._x(due))[:, 1].round(3)
        new["pos"] = np.round(model.position(due), 1)
        book = pd.concat([book, new], ignore_index=True)
        print("decided", new.to_string(index=False))
    settle(book, df)
    book.sort_values("start")[COLS].to_csv(BOOK, index=False)
    report.build()


if __name__ == "__main__":
    if "seed" in sys.argv:
        t = solar_input.table()
        t.loc[t.start < TEST_END, ["start", *SOLAR]].astype({c: "float32" for c in SOLAR}).to_parquet(SEED, compression="zstd")
    else:
        main()
