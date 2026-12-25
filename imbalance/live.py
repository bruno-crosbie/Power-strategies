"""One live step of the imbalance paper trade (GitHub Actions runs this once per half-hour).

  1. refresh the last few days of Elexon data
  2. rebuild features
  3. fit the chosen model (Linear NIV) on every settled half-hour before this month (monthly retrain)
  4. decide any half-hour whose decision time (start - 90 min) has passed but whose gate (start - 60 min) has not
  5. settle earlier decisions once SIP and MID are published
  6. rebuild docs/imbalance.html
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import data
import features
import harness
import report
from config import COST_PER_MWH, DECISION_LEAD, RESULTS

BOOK = RESULTS / "live_trades.csv"
COLS = ["start", "decided_at", "p_short", "pos", "sip", "mid", "pnl"]


def settle(book, df):
    """Fill in SIP, MID and P&L, in place, for decisions whose prices are now published."""
    px = df.set_index("start")[["sip", "mid"]]
    open_ = book.pnl.isna()
    s = book.loc[open_, "start"]
    book.loc[open_, "sip"] = px.sip.reindex(s).to_numpy()
    book.loc[open_, "mid"] = px.mid.reindex(s).to_numpy()
    settled = open_ & book.sip.notna() & book.mid.notna()
    b = book.loc[settled]
    book.loc[settled, "pnl"] = (b.pos * 0.5 * (b.sip - b.mid) - b.pos.abs() * 0.5 * COST_PER_MWH).round(2)


def main():
    data.refresh()
    df = features.build()
    now = pd.Timestamp.now(tz="UTC")

    month0 = now.floor("D").replace(day=1)
    model = harness.load_variant(harness.VARIANT_DIR / f"{report.CHOSEN}.py")
    model.fit(df[(df.start < month0) & df.spread.notna()])

    book = pd.read_csv(BOOK, parse_dates=["start", "decided_at"]) if BOOK.exists() else pd.DataFrame(columns=COLS)
    due = df[(df.start - DECISION_LEAD <= now) & (df.start - pd.Timedelta(minutes=60) > now)]
    due = due[~due.start.isin(book.start)]
    if len(due):
        from variants.linear_niv import _x
        p = model.m.predict_proba(_x(due))[:, 1]
        new = pd.DataFrame({"start": due.start.reset_index(drop=True), "decided_at": now, "p_short": p.round(3),
                            "pos": np.round(model.position(due), 1)})
        book = pd.concat([book, new], ignore_index=True)
        print("decided", new.to_string(index=False))

    settle(book, df)
    book.sort_values("start")[COLS].to_csv(BOOK, index=False)
    report.build()


if __name__ == "__main__":
    main()
