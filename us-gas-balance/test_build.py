"""Checks of the forecast record. Run: python test_build.py"""
import numpy as np
import pandas as pd

import build as B
import season as S


def main(tmp="/tmp/other_log.csv"):
    s = pd.Series(3000.0, pd.date_range("2020-01-03", "2027-01-01", freq="W-FRI"))
    week = s.index[-1] + B.WEEK
    pd.DataFrame({"week_ending": [str(week.date())], "forecast": [-100.0]}).to_csv(tmp, index=False)
    B.OTHER_LOG = tmp
    x = pd.DataFrame({"heat": 1.0, "power": 2.0, "freeze": 0.0}, [week])
    e = pd.Series(np.linspace(-20, 20, 300), pd.date_range("2021-01-01", periods=300, freq="W-FRI"))
    parts, empty = pd.Series([-200.0], [week]), B.ledger(B.HERE / "none.csv", B.W_COLS)
    early, late = pd.Timestamp("2027-01-08T15:00Z"), pd.Timestamp("2027-01-13T17:30Z")
    a = B.weekly_ledger(empty, s, x, parts, early, e)
    assert len(a) == 1 and abs(a.forecast[0] + 160) < 1e-9 and a.status[0] == "open"
    assert len(B.weekly_ledger(empty, s, x, parts, late, e)) == 0                      # past the cut-off
    b = B.weekly_ledger(a, s, x, parts - 50, early, e)
    assert len(b) == 1 and b.forecast[0] == a.forecast[0]                              # never changed
    s[week] = 2850.0
    c = B.weekly_ledger(b, s, x, parts, late, e)
    assert c.status[0] == "scored" and c.actual[0] == -150 and c.error[0] == 10
    d = pd.Series(1.0, pd.date_range("2027-01-01", "2027-10-31"))
    p = S.passed_on(d.where(d.index < "2027-04-01", 0), {"winter_share": 0.71, "summer_share": 0.5})
    assert abs(p["2027-03-31"] - 0.71 * 90) < 1e-6 and abs(p["2027-10-31"]) < 0.5       # winter effect gone by October
    print("ok")


if __name__ == "__main__":
    main()
