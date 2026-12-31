"""Weekly storage change built from the parts of the balance, scored against the EIA weekly report.

Heating demand comes from the state models and daily temperatures. Power demand comes from hourly plant output reported to EIA.
Both are known the morning after the gas week ends. Slow flows (output, LNG, exports, industry) are carried by a level that is
updated after each report.
"""
import numpy as np
import pandas as pd

import components as K

MONTH = pd.DateOffset(months=1)


def heating_daily(states, wx, first, last_day):
    """Residential and commercial demand per day, Bcf/d. Models are refitted every quarter on months published by then."""
    days = pd.date_range(first, last_day)
    out = pd.Series(index=days, dtype=float)
    first, last_day = pd.Timestamp(first), pd.Timestamp(last_day)
    for q in pd.date_range(first.to_period("Q").start_time, last_day, freq="QS"):
        last = q - K.LAG * MONTH
        d = days[(days >= q) & (days < q + 3 * MONTH)]
        total = 0
        for code in (3010, 3020):
            c = K.by_state_fit(states[code], wx, last)
            total = total + (wx.hdd.loc[d, c.index] * (c[1] + c[2])).sum(axis=1) + c[0].sum() + c[3].sum() * 0.5
        out[d] = total
    return out


def power_daily(m, gas_gen, last_day):
    """Gas burned for power per day: plant output times the burn rate of the last 12 published months."""
    monthly = gas_gen.resample("MS").mean()
    rate = (m.power / monthly).dropna()
    known = {k: rate.loc[:k - K.LAG * MONTH].iloc[-12:].mean() for k in pd.date_range("2019-04-01", last_day, freq="MS")}
    r = pd.Series(known).reindex(gas_gen.index, method="ffill")
    return gas_gen * r


def holiday(days):
    """Share of normal business activity lost: Christmas to New Year, Thanksgiving, July 4, Labor Day and Memorial Day."""
    v = pd.Series(0.0, days)
    for d in days:
        md = (d.month, d.day)
        thanks = d.month == 11 and d.weekday() in (3, 4) and 22 <= d.day - (d.weekday() - 3) <= 28
        if md in ((12, 25), (1, 1)) or thanks:
            v[d] = 1.0
        elif md == (12, 24) or (d.month == 12 and 26 <= d.day <= 31) or md in ((7, 4), (1, 2)):
            v[d] = 0.6
        elif d.weekday() == 0 and ((d.month == 9 and d.day <= 7) or (d.month == 5 and d.day >= 25)):
            v[d] = 0.6
    return v


def weeks(daily, fridays):
    """Sum of the seven gas days (Friday to Thursday) before each Friday reading."""
    r = daily.rolling(7, min_periods=7).sum()
    return r.reindex(fridays - pd.Timedelta(days=1)).set_axis(fridays)


def table(storage, heat, power, wx, state_prod, m):
    f = storage.index
    share = state_prod[list(K.FREEZE_STATES)].loc[:"2025"].iloc[-24:].mean()
    share = share / share.sum()
    x = pd.DataFrame({"heat": weeks(heat, f), "power": weeks(power, f), "freeze": weeks((wx.freeze[share.index] * share).sum(axis=1), f),
                      "hdd": weeks((wx.hdd * state_weights(m)).sum(axis=1), f), "holiday": weeks(holiday(pd.date_range(f[0] - pd.Timedelta(days=8), f[-1])), f)})
    x["y"] = storage.diff()
    return x


def state_weights(q):
    return q / q.sum()


def kalman(x, cols, q, r, prior, start, seasonal=2):
    """One-week-ahead forecasts from a regression whose coefficients drift. `prior` holds (mean, sd) for each column."""
    z = x[start:].copy()
    t = 2 * np.pi * z.index.dayofyear / 365.25
    A = np.column_stack([np.ones(len(z))] + [z[c].values for c in cols] + [f(j * t) for j in range(1, seasonal + 1) for f in (np.sin, np.cos)])
    b = np.array([prior["level"][0]] + [prior[c][0] for c in cols] + [0.0] * (2 * seasonal))
    P = np.diag(np.array([prior["level"][1]] + [prior[c][1] for c in cols] + [20.0] * (2 * seasonal)) ** 2)
    Q = np.diag([q["level"]] + [q.get(c, 0.0) for c in cols] + [q.get("season", 0.0)] * (2 * seasonal))
    f, B = [], []
    for a, y in zip(A, z.y.values):
        P = P + Q
        f.append(a @ b)
        if np.isfinite(y):
            g = P @ a / (a @ P @ a + r)
            b = b + g * (y - a @ b)
            P = P - np.outer(g, a @ P)
        B.append(b.copy())
    return pd.Series(f, z.index), pd.DataFrame(B, index=z.index, columns=["level"] + list(cols) + [f"s{i}" for i in range(2 * seasonal)])
