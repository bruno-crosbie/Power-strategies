"""Live log of US gas storage forecasts.

Each run: read the latest EIA weekly storage report, score the forecast made for it, bring the weather up to date, and
record a forecast for the next report once its Friday-to-Thursday weather week is complete. A recorded forecast is never
changed. A week with no forecast before the cut-off is logged as missed.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

import model as m
import page

HERE = Path(__file__).resolve().parent
STORAGE, DAILY = HERE / "data" / "storage.csv", HERE / "data" / "daily.csv"
CALIBRATION, LEDGER = HERE / "data" / "gfs_calibration.json", HERE / "results" / "live_forecasts.csv"
REPORT = "https://ir.eia.gov/ngs/wngsr.json"
WEEK = pd.Timedelta(days=7)
COLUMNS = ["week_ending", "status", "made_at_utc", "hdd", "cdd", "forecast", "half_width", "five_year_average",
           "actual", "implied_flow", "error", "five_year_error", "inside_range", "scored_at_utc", "note"]


def stamp(now):
    return now.strftime("%Y-%m-%dT%H:%MZ")


def fetch_report():
    r = requests.get(REPORT, timeout=60)
    r.raise_for_status()
    d = json.loads(r.content.decode("utf-8-sig"))
    s = next(x for x in d["series"] if x["name"] == "total lower 48 states")
    values = {pd.Timestamp(k): float(v) for k, v in s["data"]}
    week, before = pd.Timestamp(d["current_week"]), pd.Timestamp(d["week_ago"])
    return {"week": week, "level": values[week], "before": values[before],
            "net_change": float(s["calculated"]["net_change"]), "implied_flow": float(s["calculated"]["implied_flow"])}


def update_storage(storage, report):
    """Adds the reported week and applies any revision to the week before it."""
    if report["week"] <= storage.index[-1] - WEEK:
        raise ValueError("the report is older than the stored history")
    if report["week"] > storage.index[-1] + WEEK:
        raise ValueError(f"reports missing between {storage.index[-1].date()} and {report['week'].date()}: "
                         "add them to data/storage.csv from https://ir.eia.gov/ngs/ngshistory.xls")
    storage = storage.copy()
    storage[report["week"] - WEEK] = report["before"]
    storage[report["week"]] = report["level"]
    return storage.sort_index()


def score(ledger, report, now):
    """Fills in the outcome of the reported week. An already scored week is left as it is."""
    ledger = ledger.copy()
    key = report["week"].strftime("%Y-%m-%d")
    if len(ledger) and key < ledger.week_ending.min():
        return ledger
    if key not in set(ledger.week_ending):
        ledger.loc[len(ledger), ["week_ending", "status", "note"]] = [key, "missed", "No forecast before the cut-off"]
    i = ledger.index[ledger.week_ending == key][0]
    if pd.notna(ledger.at[i, "actual"]):
        return ledger
    ledger.at[i, "actual"], ledger.at[i, "implied_flow"] = report["net_change"], report["implied_flow"]
    ledger.at[i, "scored_at_utc"] = stamp(now)
    if ledger.at[i, "status"] == "open":
        err = report["net_change"] - ledger.at[i, "forecast"]
        ledger.at[i, "status"] = "scored"
        ledger.at[i, "error"] = round(err, 1)
        ledger.at[i, "five_year_error"] = round(report["net_change"] - ledger.at[i, "five_year_average"], 1)
        ledger.at[i, "inside_range"] = "yes" if abs(err) <= ledger.at[i, "half_width"] else "no"
    return ledger


def update_weather(daily, now, refresh):
    """Adds GFS values for days with no observation. With refresh, replaces them by station values where published."""
    daily = daily.copy()
    if refresh and (daily.source == "gfs").any():
        first = daily.index[daily.source == "gfs"][0]
        temps = m.station_temps(first)
        temps = temps[temps.notna().all(axis=1) | (temps.index < now.tz_localize(None) - pd.Timedelta(days=28))]
        for day, v in m.degree_days(temps).dropna().iterrows():
            if day in daily.index:
                daily.loc[day] = [round(v.hdd, 3), round(v.cdd, 3), "station"]
    cal = json.loads(CALIBRATION.read_text())["cities"]
    slope, shift = pd.Series({c: v[0] for c, v in cal.items()}), pd.Series({c: v[1] for c, v in cal.items()})
    yesterday = now.tz_localize(None).normalize() - pd.Timedelta(days=1)
    for day in pd.date_range(daily.index[-1] + pd.Timedelta(days=1), yesterday):
        raw = m.gfs_day(day)
        if raw is None:
            print(f"GFS run for {day.date()} not available")
            break
        v = m.degree_days((raw * slope + shift).to_frame(day).T).iloc[0]
        daily.loc[day] = [round(v.hdd, 3), round(v.cdd, 3), "gfs"]
    return daily


def cut_off(week):
    """Noon Eastern on the Wednesday after the week ends. The earliest holiday releases are at this time."""
    return (week + pd.Timedelta(days=5, hours=12)).tz_localize("America/New_York")


def forecast(ledger, storage, daily, now):
    """Records one forecast for the week after the latest report, if it can still be made in time."""
    week = storage.index[-1] + WEEK
    key = week.strftime("%Y-%m-%d")
    hdd, cdd = m.week_sum(daily.hdd, week), m.week_sum(daily.cdd, week)
    if key in set(ledger.week_ending) or not np.isfinite(hdd + cdd):
        return ledger
    if now >= cut_off(week):
        print(f"{key}: cut-off passed, no forecast recorded")
        return ledger
    b, errors = m.run_filter(storage, daily)
    ledger = ledger.copy()
    row = {"week_ending": key, "status": "open", "made_at_utc": stamp(now), "hdd": round(hdd, 1), "cdd": round(cdd, 1),
           "forecast": round(float(m.features(week, hdd, cdd) @ b), 1), "half_width": round(m.half_width(errors, week), 1),
           "five_year_average": round(m.five_year_average(storage, week), 1)}
    ledger.loc[len(ledger), list(row)] = list(row.values())
    print("recorded", row)
    return ledger


def load():
    storage = pd.read_csv(STORAGE, index_col="week_ending", parse_dates=True).bcf.astype(float)
    daily = pd.read_csv(DAILY, index_col="date", parse_dates=True)
    ledger = pd.read_csv(LEDGER, dtype={c: object for c in COLUMNS})
    for c in ("hdd", "cdd", "forecast", "half_width", "five_year_average", "actual", "implied_flow", "error", "five_year_error"):
        ledger[c] = ledger[c].astype(float)
    return storage, daily, ledger[COLUMNS]


def run(now=None):
    now = pd.Timestamp(now or datetime.now(timezone.utc))
    storage, daily, ledger = load()
    report = fetch_report()
    is_new = report["week"] > storage.index[-1]
    storage = update_storage(storage, report)
    ledger = score(ledger, report, now)
    daily = update_weather(daily, now, refresh=is_new)
    ledger = forecast(ledger, storage, daily, now)

    storage.rename("bcf").astype(int).to_csv(STORAGE, index_label="week_ending")
    daily.to_csv(DAILY, index_label="date")
    ledger.to_csv(LEDGER, index=False)
    page.build(storage, daily, ledger, now)


if __name__ == "__main__":
    run()
