"""Daily paper trade of the California day-ahead selling strategy. Rules: ../rules-live.md

Each run scores finished days, then records tomorrow's limit offers if the market is still open. Recorded offers are
never changed. A day with no offers before the close is logged as missed.
"""
import json
import os
import sys
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

import inputs as I

HERE = Path(__file__).resolve().parent
PRICES, DEMAND, STRESS = HERE / "data/prices.csv", HERE / "data/demand.csv", HERE / "data/stress_history.csv"
OFFERS, DAILY = HERE / "results/offers.csv", HERE / "results/daily.csv"
PAGE = HERE.parents[1] / "docs/us/data/live.json"

MAX_MW, FLOOR = 50, 15          # largest offer at each hub, and the smallest forecast risk used for sizing ($/MWh)
MARGIN = 1.0                    # the forecast gap must exceed this before selling, $/MWh
COST = .75                      # charges taken off each MWh sold
GRID = np.arange(-150, 1000.01, .25)    # auction prices tried when finding each limit
OFFER_COLUMNS = ["date", "h", "hub", "mw", "limit", "risk", "stand_aside", "made_at_utc"]
DAILY_COLUMNS = ["date", "status", "stand_aside", "mwh", "profit", "always_mwh", "always_profit", "made_at_utc", "note"]


def close(day):
    """The market closes at 10:00 Pacific the day before delivery. The last ten minutes are left unused."""
    return (day - I.DAY + pd.Timedelta(hours=9, minutes=50)).tz_localize("America/Los_Angeles")


def make_offers(day, prices, demand, stress, wx, gas):
    """Offers for one day: size from the first model, lowest acceptable price from the second."""
    f = I.fundamentals(day, demand, wx, gas)
    today = pd.Series({"heat": f.hdd.mean(), "cool": f.cdd.mean(), "net": f.nl_r.max()}).round(5)
    past = pd.concat([stress[stress.index < day], today.to_frame(day).T])
    aside = bool((past.rank(pct=True).iloc[-1] > .9).any())
    d = I.price_history(day, prices).merge(
        f[["b", "t", "hdd", "cdd", "ws", "sr", "dT", "dW", "nl_r", "nl_d", "w_r", "w_d", "s_d", "hh"]], on="b", how="left")
    d = d.dropna(subset=["sc", "s28", "a28"]).reset_index(drop=True)
    if d.empty:
        raise I.NotReady("not enough price history")
    config = json.loads((I.MODELS / "config.json").read_text())
    grid = I.with_auction_price(d.loc[d.index.repeat(len(GRID))].reset_index(drop=True), np.tile(GRID, len(d)))
    risk, gap = 0, 0
    for seed, scale in zip((1, 2), config["scale"]):
        size = lgb.Booster(model_file=str(I.MODELS / f"size_{seed}.txt")).predict(d[config["size_features"]])
        s = np.exp(size) * scale * d.sc.values
        g = lgb.Booster(model_file=str(I.MODELS / f"gap_{seed}.txt")).predict(grid[config["gap_features"]])
        risk = risk + s / 2
        gap = gap + g.reshape(len(d), -1) * s[:, None] / 2
    sell = gap > MARGIN
    limit = np.where(sell.any(axis=1), GRID[sell.argmax(axis=1)], np.nan)
    o = pd.DataFrame({"date": day, "h": d.h, "hub": d.hub, "mw": (MAX_MW * FLOOR / np.maximum(risk, FLOOR)).round(1),
                      "limit": limit, "risk": risk.round(2), "stand_aside": aside})
    return o, today


def settle(offers, prices):
    """Profit of each offer that cleared, and of selling the same sizes in every hour of every day."""
    x = offers.merge(prices, on=["date", "h", "hub"], how="left")
    gain = x.mw * (x.da - x.rt - COST)
    sold = (x.da >= x["limit"]) & ~x.stand_aside & gain.notna()
    return x.assign(sold=sold, profit=gain.where(sold, 0.), always=gain)


def score(daily, offers, prices):
    """Scores days whose prices are complete. A scored day is left as it is."""
    daily = daily.copy()
    ready = I.days_with(prices, "da") & I.days_with(prices, "rt")
    for i in daily.index[(daily.status == "open") & daily.date.isin(ready)]:
        x = settle(offers[offers.date == daily.at[i, "date"]], prices)
        daily.loc[i, ["status", "mwh", "profit", "always_mwh", "always_profit"]] = [
            "scored", round(x.mw[x.sold].sum(), 1), round(x.profit.sum(), 2), round(x.mw[x.always.notna()].sum(), 1), round(x.always.sum(), 2)]
    return daily


def log_missed(daily, now):
    """Adds a row for each day since the log began whose market closed with no offers recorded."""
    if daily.empty:
        return daily
    day, rows = daily.date.max() + I.DAY, []
    while now >= close(day):
        rows.append({"date": day, "status": "missed", "note": "No offers before the market closed"})
        day += I.DAY
    return pd.concat([daily, pd.DataFrame(rows, columns=DAILY_COLUMNS)], ignore_index=True) if rows else daily


def update_prices(prices, now):
    today = now.tz_convert("America/Los_Angeles").tz_localize(None).normalize()
    first = min(max(I.days_with(prices, k)) for k in ("da", "rt")) + I.DAY
    return I.merge(prices, I.fetch_prices(first, today + 2 * I.DAY), ["date", "h", "hub"])


def update_demand(demand, day):
    """Refreshes the last ten days, because early values are revised."""
    since = min(demand.date.max(), day - 10 * I.DAY)
    for half in sorted({(d.year, d.month > 6): d for d in (since, day - 2 * I.DAY)}.values()):
        try:
            new = I.fetch_demand(half)
        except I.NotReady as e:    # the first file of a new half-year can be late; the caller checks how old the data is
            print(e)
            continue
        demand = I.merge(demand, new[(new.date >= since) & (new.date <= day - 2 * I.DAY)], ["date", "h"])
    return demand


def load():
    read = lambda p, c=None: pd.read_csv(p, parse_dates=["date"]) if p.exists() else pd.DataFrame(columns=c)
    offers, daily = read(OFFERS, OFFER_COLUMNS), read(DAILY, DAILY_COLUMNS)
    daily = daily.astype({"note": object, "made_at_utc": object})
    return read(PRICES), read(DEMAND), read(STRESS).set_index("date"), offers, daily


def write_page(daily, offers, prices, now):
    rows = [dict(d=str(r.date.date()), s=r.status, a=bool(r.stand_aside) if pd.notna(r.stand_aside) else False,
                 p=None if pd.isna(r.profit) else round(r.profit), e=None if pd.isna(r.always_profit) else round(r.always_profit),
                 v=None if pd.isna(r.mwh) else round(r.mwh)) for r in daily.itertuples()]
    last = None
    if len(offers):
        x = settle(offers[offers.date == offers.date.max()], prices)
        num = lambda s: [None if pd.isna(v) else round(float(v), 2) for v in s]
        last = dict(d=str(x.date.iloc[0].date()), aside=bool(x.stand_aside.iloc[0]), made=str(x.made_at_utc.iloc[0]),
                    hubs={h: dict(h=g.h.astype(int).tolist(), mw=num(g.mw), limit=num(g["limit"]), da=num(g.da), rt=num(g.rt)) for h, g in x.groupby("hub")})
    if PAGE.exists() and {k: v for k, v in json.loads(PAGE.read_text()).items() if k != "updated"} == dict(days=rows, last=last):
        return    # nothing new, so no commit is needed
    PAGE.write_text(json.dumps(dict(updated=f"{now:%Y-%m-%dT%H:%MZ}", days=rows, last=last), separators=(",", ":")))


def run(dry=False):
    now = pd.Timestamp.now(tz="UTC")
    prices, demand, stress, offers, daily = load()
    problem = None
    day = now.tz_convert("America/Los_Angeles").tz_localize(None).normalize() + I.DAY
    try:
        prices = update_prices(prices, now)
    except (I.NotReady, I.requests.RequestException) as e:
        problem = f"prices: {e}"
    daily = score(daily, offers, prices)

    if now < close(day) and day not in set(daily.date) and not problem:
        try:
            if day - I.DAY not in I.days_with(prices, "da"):
                raise I.NotReady("day-ahead prices for the day before delivery are missing")
            note = ""
            demand = update_demand(demand, day)
            if demand.dropna(subset=["demand"]).date.max() < day - 2 * I.DAY or (day - 2 * I.DAY) not in I.days_with(prices, "rt"):
                note = "Newest demand or real-time prices were not published in time"
                if now < close(day) - pd.Timedelta(minutes=75) and not dry:
                    raise I.NotReady("waiting for the newest demand or real-time prices")
            new, today = make_offers(day, prices, demand, stress, I.weather(day), I.henry_hub())
            made = pd.Timestamp.now(tz="UTC")
            if made >= close(day):
                raise I.NotReady("the market closed while offers were being made")
            new["made_at_utc"] = f"{made:%Y-%m-%dT%H:%MZ}"
            daily = log_missed(daily, now)
            offers = pd.concat([offers, new], ignore_index=True) if len(offers) else new
            row = pd.DataFrame([{"date": day, "status": "open", "stand_aside": new.stand_aside.iloc[0], "made_at_utc": new.made_at_utc.iloc[0], "note": note}], columns=DAILY_COLUMNS)
            daily = pd.concat([daily, row], ignore_index=True) if len(daily) else row
            stress.loc[day] = today
            print(f"{day.date()}: offers recorded, stand aside {new.stand_aside.iloc[0]}. {note}")
        except (I.NotReady, I.requests.RequestException) as e:
            problem = str(e)
    daily = log_missed(daily, now)
    if problem:
        print(f"{day.date()}: {problem}")
    recorded = bool((daily.date == day).any())
    if dry:
        print(new.to_string() if "new" in locals() else "no offers")
        return recorded
    OFFERS.parent.mkdir(exist_ok=True)
    prices.to_csv(PRICES, index=False)
    demand.to_csv(DEMAND, index=False)
    stress.sort_index().to_csv(STRESS, index_label="date")
    offers.to_csv(OFFERS, index=False)
    daily.to_csv(DAILY, index=False)
    write_page(daily, offers, prices, now)
    return recorded


def time_left():
    now = pd.Timestamp.now(tz="UTC")
    return close(now.tz_convert("America/Los_Angeles").tz_localize(None).normalize() + I.DAY) - now


if __name__ == "__main__":
    if "--dry-run" in sys.argv:
        run(dry=True)
    else:
        # GitHub may start only one or two of the scheduled runs a day, hours late. A run that finds the market open
        # therefore stays, for up to five hours, until the offers are recorded. The workflow then starts another if needed.
        end = time.monotonic() + 5 * 3600
        recorded = run()
        while not recorded and time_left() > pd.Timedelta(minutes=10) and time.monotonic() < end:
            time.sleep(1800 if time_left() > pd.Timedelta(minutes=110) else 600)
            recorded = run()
        if "GITHUB_OUTPUT" in os.environ:
            again = not recorded and time_left() > pd.Timedelta(minutes=10)
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"again={str(again).lower()}\n")
