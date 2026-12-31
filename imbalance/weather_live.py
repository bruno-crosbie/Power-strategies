"""One live step of the weather version of the model, paper traded alongside the current one. Runs after live.py.

The rule is price check B of weather-engine/RULES.md: logistic regression on recent market inputs plus the gap between the weather engine
and the system operator for wind and for demand, refitted monthly on the last two years, traded when the chance is more than 15 points from
even. Costs, limits and settlement are those of live.py. It keeps its own record, results/live_trades_weather.csv.

The gaps come from weather-engine/quick.py, which must run just before. A half-hour without them is left blank.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import features
import report
from config import DECISION_LEAD, MAX_MW, RESULTS, ROOT
from live import settle

BOOK = RESULTS / "live_trades_weather.csv"
ENGINE = ROOT.parent / "weather-engine"
GAPS = ["gap_w", "gap_d"]
BASE = ["niv_last", "niv_mean_2h", "spread_mean_2h", "wind_err_mean_2h", "demand_err_mean_2h"]
COLS = ["start", "decided_at", "p_short", "pos", *GAPS, "sip", "mid", "pnl"]
EDGE = 0.15


def _x(d):
    a = 2 * np.pi * d.sp / 48
    return d[BASE + GAPS].assign(s=np.sin(a), c=np.cos(a)).fillna(0).to_numpy()


def _gaps(d):
    return pd.DataFrame({"gap_w": d.wind_p - d.wind_op, "gap_d": d.demand_p - d.demand_op})


def main():
    df = features.load()                                            # live.py has just rebuilt it
    df["spread"] = df.spread.where(df.spread.abs() > 1e-6, 0.0)
    now = pd.Timestamp.now(tz="UTC")
    book = pd.read_csv(BOOK, parse_dates=["start", "decided_at"]) if BOOK.exists() else pd.DataFrame(columns=COLS)

    # gaps as they were known 2 hours ahead: from the backtest, then from this record
    past = _gaps(pd.read_parquet(ENGINE / "results" / "history2_2h.parquet"))
    d = df.join(past, on=df.start.dt.floor("h"))
    if len(book):
        own = book.set_index("start")[GAPS].astype(float)
        for c in GAPS:
            d[c] = d[c].fillna(d.start.map(own[c]))

    month0 = now.floor("D").replace(day=1)
    train = d[(d.start < month0) & (d.start >= month0 - pd.DateOffset(years=2)) & d.spread.notna() & (d.spread != 0) & d.gap_w.notna()]
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(_x(train), train.spread > 0)

    due = d[(d.start - DECISION_LEAD <= now) & (d.start - pd.Timedelta(minutes=60) > now) & ~d.start.isin(book.start)].copy()
    f = ENGINE / "data" / "state" / "gaps.csv"
    if len(due) and f.exists():
        g = pd.read_csv(f, parse_dates=["t"]).set_index("t").pipe(_gaps)
        for c in GAPS:
            due[c] = due.start.dt.floor("h").map(g[c])
        due = due.dropna(subset=GAPS)
        if len(due):
            e = model.predict_proba(_x(due))[:, 1] - 0.5
            new = due[["start"]].join(due[GAPS].round(1)).reset_index(drop=True)
            new["decided_at"], new["p_short"] = now, (e + 0.5).round(3)
            new["pos"] = np.where(np.abs(e) > EDGE, np.sign(e) * MAX_MW * np.clip((np.abs(e) - EDGE) / 0.15, 0.3, 1), 0.0).round(1)
            book = pd.concat([book, new], ignore_index=True) if len(book) else new.reindex(columns=COLS)
            print("decided", new.to_string(index=False))
    elif len(due):
        print("::warning::no current weather gaps, half-hour left blank")
    if len(book):
        book[["sip", "mid", "pnl"]] = book[["sip", "mid", "pnl"]].astype(float)
        settle(book, df)
        book.sort_values("start")[COLS].to_csv(BOOK, index=False)
        report.build()


if __name__ == "__main__":
    main()
