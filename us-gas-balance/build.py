"""Brings the US gas balance up to date and writes the files behind docs/us/balance/.

Each run: downloads the latest EIA, NOAA and grid data, scores earlier weekly and monthly forecasts, records new ones, and works out
the storage range to the end of March and October. A recorded forecast is never changed.
"""
import json
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import components as K
import data as D
import gfs
import season as S
import weekly as W

HERE = D.HERE
RESULTS, OUT = HERE / "results", HERE.parent / "docs" / "us" / "balance" / "data"
WEEKLY, MONTHLY = RESULTS / "weekly_forecasts.csv", RESULTS / "monthly_forecasts.csv"
OTHER_LOG = HERE.parent / "us-gas" / "results" / "live_forecasts.csv"
WEEK, DAY, MONTH = pd.Timedelta(days=7), pd.Timedelta(days=1), pd.DateOffset(months=1)
PRIOR = {"level": (700, 200), "heat": (-1, 0.2), "power": (-1, 0.2), "freeze": (0, 1), "holiday": (5, 5)}      # fixed in RULES.md
PARTS = ["heat", "power", "freeze", "holiday"]
SHARE = 0.6                                                   # weight of the parts model, fixed in RULES.md
WINTER = (11, 12, 1, 2, 3)
W_COLS = ["week_ending", "status", "made_at_utc", "heat", "power", "freeze", "parts", "weather_only", "forecast", "half_width",
          "five_year_average", "actual", "error", "five_year_error", "inside_range"]
M_COLS = ["made_at_utc", "outlook", "month", "total", "withdrawal", "eia_total", "eia_withdrawal", "actual_total", "actual_withdrawal"]


# ---------- inputs ----------
def temperatures(today):
    """Observed state temperatures, then GFS up to yesterday, then the ten-year average to the end of the month."""
    old = [pd.read_csv(HERE / "data" / f"temps_{k}.csv.gz", index_col="date", parse_dates=True) for k in ("mean", "min")]
    new = D.state_temps(start=(old[0].index[-1] + DAY).strftime("%Y-%m"), codes=True)
    mean, low = (n.combine_first(o)[list(D.STATES)].sort_index() for o, n in zip(old, new))
    seen = mean.index[-1]
    for day in pd.date_range(seen + DAY, today - DAY):
        x = gfs.states(day)
        if x is None:
            break
        mean.loc[day], low.loc[day] = x[0], x[1]
    known = mean.index[-1]
    for day in pd.date_range(known + DAY, known + pd.offsets.MonthEnd(0)):
        past = [day - pd.DateOffset(years=j) for j in range(1, 11)]
        mean.loc[day], low.loc[day] = mean.reindex(past).mean(), low.reindex(past).mean()
    return mean, low, seen, known


def outlook(today):
    for back in range(3):
        k = today - pd.DateOffset(months=back)
        s = D.steo(k.year, k.month)
        if s is not None:
            return k.strftime("%Y-%m"), s
    raise RuntimeError("no recent EIA outlook found")


def grid_daily():
    old = pd.read_csv(HERE / "data" / "grid_daily.csv", index_col="date", parse_dates=True)
    new = D.grid(known=pd.DataFrame()).groupby(level=1).agg(["sum", "count"])
    n = new[("gas", "count")]
    new = new.xs("sum", axis=1, level=1)[n >= n.max() - 1]                 # drop the last day if regions are missing
    return new.combine_first(old)


# ---------- weekly ----------
def five_year(storage, friday):
    d = storage.resample("D").interpolate()
    return float(np.mean([d[friday - pd.DateOffset(years=j)] - d[friday - pd.DateOffset(years=j) - WEEK] for j in range(1, 6)]))


def cut_off(week):
    return (week + pd.Timedelta(days=5, hours=12)).tz_localize("America/New_York")


def half_width(errors, week):
    e = errors.abs()
    return float(np.quantile(e[e.index.month.isin(WINTER) == (week.month in WINTER)].iloc[-60:], 0.8))


def weekly_ledger(led, storage, x, parts, now, errors):
    """Scores reported weeks and records the next one before its cut-off. `parts` are the forecasts of the parts model."""
    stamp = now.strftime("%Y-%m-%dT%H:%MZ")
    led = led.copy()
    for i in led.index[led.status == "open"]:
        w = pd.Timestamp(led.at[i, "week_ending"])
        if w in storage.index:
            a = float(storage.diff()[w])
            led.loc[i, ["status", "actual", "error", "five_year_error"]] = ["scored", a, round(a - led.at[i, "forecast"], 1), round(a - led.at[i, "five_year_average"], 1)]
            led.at[i, "inside_range"] = "yes" if abs(led.at[i, "error"]) <= led.at[i, "half_width"] else "no"
    week = storage.index[-1] + WEEK
    key = week.strftime("%Y-%m-%d")
    other = pd.read_csv(OTHER_LOG).set_index("week_ending").forecast
    if key in set(led.week_ending) or week not in parts.index or not np.isfinite(parts[week]) or not np.isfinite(other.get(key, np.nan)) or now >= cut_off(week):
        return led
    f = SHARE * parts[week] + (1 - SHARE) * other[key]
    row = [key, "open", stamp] + [round(float(x.at[week, c]), 1) for c in ("heat", "power", "freeze")]
    row += [round(float(v), 1) for v in (parts[week], other[key], f, half_width(errors, week), five_year(storage, week))]
    led.loc[len(led), W_COLS[:11]] = row
    print("recorded", row)
    return led


def blend_errors(led):
    """Errors of the blend: the test file, then the live log."""
    t = pd.read_csv(RESULTS / "weekly_test.csv", index_col="week_ending", parse_dates=True)
    live = led[led.status == "scored"].set_index("week_ending").error
    live.index = pd.to_datetime(live.index)
    return pd.concat([t.actual - t.blend, live.astype(float)])


# ---------- outlook to the season ends ----------
def season_outlook(m, states, wx, origin, last, start, level, eia, cfg):
    """Daily central path from the last reading, one path per weather year, and the range at each season end."""
    ends = sorted([pd.Timestamp(origin.year + (origin.month > a), a, d) for a, d in ((3, 31), (10, 31))])
    ends = [e for e in ends if e <= eia.withdrawal.last_valid_index() + pd.offsets.MonthEnd(0)]
    months = pd.date_range(origin, ends[-1], freq="MS")
    effect = S.weather_effect(m, states, wx, origin, months, range(1, origin.year - 1994), last)
    days = pd.date_range(start + DAY, ends[-1])
    mon = days.to_period("M").to_timestamp()
    centre = level - np.cumsum(eia.withdrawal.reindex(mon).values)
    paths = {}
    for y in effect:
        shock = pd.Series(np.nan_to_num(effect[y].reindex(mon).values), days)
        paths[y] = centre - S.passed_on(shock, cfg).values
    paths = pd.DataFrame(paths, index=days)
    out = []
    for e in ends:
        ahead = (e.year - origin.year) * 12 + e.month - origin.month + 1
        table = cfg["other_error_sd"]["march" if e.month == 3 else "october"]
        sd = np.interp(ahead, table["months_ahead"], table["bcf"])
        x = paths.loc[e]
        z = np.quantile(np.random.default_rng(0).normal(size=20000), np.linspace(0.005, 0.995, 100)) * sd
        cloud = (x.values[:, None] + z[None]).ravel()
        out.append({"end": str(e.date()), "centre": round(float(centre[days == e][0])), "p10": round(float(np.quantile(cloud, 0.1))),
                    "p50": round(float(np.quantile(cloud, 0.5))), "p90": round(float(np.quantile(cloud, 0.9))), "other_sd": round(float(sd)),
                    "years": {str(int(y)): round(float(v)) for y, v in x.items()}})
    return pd.Series(centre, days), paths, out, effect


# ---------- monthly record ----------
def monthly_ledger(led, m, f, tag, eia, now):
    led = led.copy()
    for i in led.index:
        k = pd.Timestamp(led.at[i, "month"])
        if pd.isna(led.at[i, "actual_total"]) and k in m.index:
            led.loc[i, ["actual_total", "actual_withdrawal"]] = [round(m.total[k], 2), round(m.withdrawal[k], 2)]
    if tag not in set(led.outlook):
        for k in f.index[:6]:
            led.loc[len(led), M_COLS[:7]] = [now.strftime("%Y-%m-%dT%H:%MZ"), tag, str(k.date()), round(f.total[k], 2), round(f.withdrawal[k], 2),
                                             round(eia.total[k], 2), round(eia.withdrawal[k], 2)]
    return led


def ledger(path, cols):
    return pd.read_csv(path, dtype={c: object for c in cols}).reindex(columns=cols).apply(lambda s: s if s.name in ("week_ending", "status", "made_at_utc", "outlook", "month", "inside_range") else s.astype(float)) \
        if path.exists() else pd.DataFrame({c: pd.Series(dtype=object if c in ("week_ending", "status", "made_at_utc", "outlook", "month", "inside_range") else float) for c in cols})


def dump(name, obj):
    def clean(v):
        if isinstance(v, dict):
            return {str(k): clean(x) for k, x in v.items()}
        if isinstance(v, (list, tuple, np.ndarray, pd.Series, pd.Index)):
            return [clean(x) for x in v]
        if isinstance(v, (float, np.floating)):
            return None if not np.isfinite(v) else (int(v) if float(v).is_integer() else float(v))
        return v.item() if isinstance(v, np.generic) else v
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(clean(obj), separators=(",", ":"), allow_nan=False))


def run(now=None):
    now = pd.Timestamp(now or datetime.now(timezone.utc))
    today = now.tz_localize(None).normalize()
    b = D.bulk()
    m, lng = D.national(b), D.lng_terminals(b)
    m = m[m.total.notna() & m.dry.notna()]
    m = m.ffill(limit=1)
    states = {c: D.by_state(b, c) for c in (3010, 3020, 3035, 3045, 9050)}
    stock = D.weekly_storage(b)
    weekly_json = pd.read_csv(OTHER_LOG.parent.parent / "data" / "storage.csv", index_col="week_ending", parse_dates=True).bcf.astype(float)
    storage = stock.us.combine_first(weekly_json)              # the bulk file can be a day late
    mean, low, seen, known = temperatures(today)
    wx = K.Weather(mean, low)
    g = grid_daily()
    tag, eia = outlook(today)
    origin = (today + MONTH if today.day >= 20 else today).replace(day=1)
    last = min(origin - K.LAG * MONTH, m.index[-1])
    print("monthly data to", m.index[-1].date(), "| storage to", storage.index[-1].date(), "| temperature seen", seen.date(), "GFS to", known.date(), "| outlook", tag)

    # weekly
    heat = W.heating_daily(states, wx, "2019-06-01", known)
    power = W.power_daily(m, g.gas, g.index[-1])
    fridays = storage["2019-06-28":]
    nxt = storage.index[-1] + WEEK
    fridays = pd.concat([fridays, pd.Series(np.nan, [nxt])])
    x = W.table(fridays, heat, power, wx, states[9050], states[3010].iloc[-24:].mean())
    if known < nxt - DAY:
        x.loc[nxt, PARTS] = np.nan
    ready = x[PARTS].loc[nxt].notna().all()
    parts, coef = W.kalman(x if ready else x[:-1], PARTS, {"level": 10}, 100, PRIOR, "2019-06-28")
    led = ledger(WEEKLY, W_COLS)
    led = weekly_ledger(led, storage, x, parts, now, blend_errors(led))
    led.to_csv(WEEKLY, index=False)

    # monthly
    months = pd.date_range(origin, eia.withdrawal.last_valid_index(), freq="MS")
    gm = g.gas.resample("MS").mean()
    drawn = K.drawn_from_weekly(storage)
    f = K.forecast(m, states, wx, origin, months, steo=eia, gas_gen=gm, drawn=drawn, last=last, full=True)
    near, f = f.loc[:origin - DAY], f.loc[origin:].copy()
    usual = K.usual(m.withdrawal, months, last)
    f["withdrawal"] = K.pulled_back(f.withdrawal, usual)
    mled = monthly_ledger(ledger(MONTHLY, M_COLS), m, f, tag, eia, now)
    mled.to_csv(MONTHLY, index=False)

    # season ends
    cfg = json.loads((RESULTS / "season_settings.json").read_text())
    level, start = float(storage.iloc[-1]), storage.index[-1]
    if ready and led.status.iloc[-1:].eq("open").any():
        level, start = level + float(led.forecast.iloc[-1]), nxt
    centre, paths, ends, effect = season_outlook(m, states, wx, origin, last, start, level, eia, cfg)

    # page files
    r = lambda s, n=2: [None if not np.isfinite(v) else round(float(v), n) for v in s]
    cols = ["dry", "res", "com", "ind", "power", "lease", "pipe", "vehicle", "lng", "net_mx", "net_ca", "other_imports", "withdrawal", "total"]
    hist = m["2015":]
    fut = pd.concat([near, f])
    all_ = pd.concat([hist[cols], fut[cols]])
    all_ = all_[~all_.index.duplicated()]
    dump("monthly", {"start": "2015-01", "n_actual": len(hist), "n_near": len(near), "series": {c: r(all_[c]) for c in cols},
                     "eia": {c: r(eia[c].reindex(months)) for c in ("dry", "total", "lng", "power", "res", "com", "ind", "withdrawal")},
                     "eia_tag": tag, "lng": {k: r(lng[k]["2016":]) for k in lng}, "lng_start": str(lng.index[0].date())[:7], "grid": {
                         "start": "2018-07", **{k: r(g[k].resample("MS").mean() / 1000, 3) for k in ("gas", "coal", "nuclear", "wind", "solar", "hydro")}}})
    ix = pd.date_range("2019-01-01", max(states[3010].last_valid_index(), m.index[-1]), freq="MS")
    sens, warm = pd.Series(0.0, D.STATES), pd.Series(0.0, D.STATES)
    for c in (3010, 3020, 3045):
        z = K.by_state_fit(states[c], wx, last, cooling=c == 3045)
        sens += z[1] + z[2]
        if c == 3045:
            warm = z[4] + z[5] / 10 * 20                 # slope at 10 cooling degrees
    dump("states", {"start": "2019-01", "codes": list(D.STATES), "homes": {s: r((states[3010][s].reindex(ix) + states[3020][s].reindex(ix)) * 1000, 0) for s in D.STATES},
                    "power": {s: r(states[3045][s].reindex(ix) * 1000, 0) for s in D.STATES}, "industry": {s: r(states[3035][s].reindex(ix) * 1000, 0) for s in D.STATES},
                    "colder": r(sens * 1000, 0), "hotter": r(warm.reindex(D.STATES) * 1000, 0)})
    st = stock.combine_first(pd.DataFrame({"us": storage}))["2017":]
    dump("storage", {"weeks": [str(k.date()) for k in st.index], **{k: r(st[k], 0) for k in st}, "start": str(start.date()), "start_level": round(level),
                     "days": [str(k.date()) for k in centre.index[::7]], "centre": r(centre.iloc[::7], 0), "paths": {str(int(y)): r(paths[y].iloc[::7], 0) for y in paths},
                     "ends": ends, "effect": {"months": [str(k.date())[:7] for k in effect.index], **{str(int(y)): r(effect[y]) for y in effect}},
                     "pass": cfg})
    k = x.loc["2026-01":]
    c = coef.reindex(x.index).shift(1).loc[k.index]
    dump("live", {"updated": now.strftime("%Y-%m-%dT%H:%MZ"), "monthly_to": str(m.index[-1].date())[:7], "temps_seen": str(seen.date()), "temps_to": str(known.date()),
                  "grid_to": str(g.index[-1].date()), "outlook": tag, "weekly": led.where(led.notna(), None).to_dict("records"), "monthly": mled.where(mled.notna(), None).to_dict("records"),
                  "parts": {"weeks": [str(q.date()) for q in k.index], "heat": r(k.heat, 1), "power": r(k.power, 1), "actual": r(k.y, 0), "model": r(parts.reindex(k.index), 1)}})
    print({k: v for k, v in zip(("ends",), ([{a: e[a] for a in ("end", "centre", "p10", "p90")} for e in ends],))})


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
