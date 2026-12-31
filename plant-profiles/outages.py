"""Outage notices: how early, how accurate and how often revised, by company; and a forecast of the real return time (RULES.md, Test 2)."""
import re

import numpy as np
import pandas as pd

from fetch import DATA, HERE
from model import fleet

RES = HERE / "results"
CAUSE = [("boiler or steam", r"boiler|hrsg|feed|steam|tube|condens"), ("turbine or generator", r"turbine|generator|\bgt\b|rotor|vibration"), ("fuel or gas supply", r"fuel|gas supply|mill|coal"),
         ("electrical", r"electric|transformer|cable|breaker|switch|excit"), ("control or instrument", r"control|instrument|\bc&i\b|software|comms"),
         ("planned work", r"planned|overhaul|maint|outage season"), ("ambient", r"ambient|weather|temperature|sea water"), ("under investigation", r"investigat|unknown|tbc")]


def cause(s):
    s = str(s).lower()
    if re.search(r"unplanned|forced", s) and not any(re.search(r, s) for _, r in CAUSE[:5]):
        return "not stated"
    return next((n for n, r in CAUSE if re.search(r, s)), "not stated")


def notices():
    r = pd.concat([pd.read_parquet(f) for f in sorted((DATA / "remit").glob("*.parquet"))], ignore_index=True)
    for c in ("publishTime", "eventStartTime", "eventEndTime"):
        r[c] = pd.to_datetime(r[c], utc=True, errors="coerce", format="ISO8601")
    r = r.drop_duplicates(["mrid", "revisionNumber", "publishTime"]).sort_values(["mrid", "publishTime", "revisionNumber"])
    return r


def match(r, fl):
    """Notice unit name to Elexon unit code, by Elexon code or National Grid code."""
    ng = {**fl.set_index("ng").u.to_dict(), **{u: u for u in fl.u}, **{u.split("_", 1)[1]: u for u in fl.u if u[1] == "_" and u[2] != "_"}}
    return r.affectedUnit.map(ng).fillna(r.assetId.map(ng))


def cases(r):
    """One row per outage message id: first notice and what happened to it afterwards."""
    g = r.groupby("mrid")
    a = g.first()[["u", "participantId", "fuelType", "unavailabilityType", "eventType", "publishTime", "eventStartTime", "eventEndTime", "normalCapacity", "availableCapacity", "cause"]]
    a["revisions"] = g.size()
    a["last_end"] = g.eventEndTime.last()
    a["last_status"] = g.eventStatus.last()
    a["end_moves"] = r.assign(m=g.eventEndTime.diff().abs() > pd.Timedelta("1h")).groupby("mrid").m.sum()
    a["lag_h"] = (a.publishTime - a.eventStartTime).dt.total_seconds() / 3600
    a["stated_h"] = (a.eventEndTime - a[["publishTime", "eventStartTime"]].max(axis=1)).dt.total_seconds() / 3600
    a["lost"] = a.normalCapacity - a.availableCapacity
    a["cause_group"] = a.cause.map(cause)
    return a.reset_index()


def actual_return(a, mel):
    """First half-hour after the start with the declared limit over 50% of capacity for 2 h running."""
    out = {}
    for u, x in a.groupby("u"):
        m = mel.get(u)
        if m is None:
            continue
        s, cap = m
        ok = (s > .5 * cap).rolling(4).sum().shift(-3) == 4
        t = s.index.values
        good = t[ok.values]
        down = t[(s <= .5 * cap).values]
        for i, st in zip(x.index, x.eventStartTime):
            st = np.datetime64(st.tz_convert(None))
            j = np.searchsorted(down, st - np.timedelta64(30, "m"))
            if j >= len(down) or down[j] > st + np.timedelta64(3, "h"):
                continue                                            # the limit never fell: no outage visible in the records
            k = np.searchsorted(good, max(down[j], st))
            end = good[k] if k < len(good) else np.datetime64("NaT")
            out[i] = (down[j], end)
    return pd.DataFrame.from_dict(out, orient="index", columns=["down", "ret"])


def limits(us):
    fs = sorted((DATA / "mel").glob("*.parquet"))
    d = pd.concat([pd.read_parquet(f, filters=[("u", "in", list(us))]) for f in fs])
    m = pd.concat([pd.read_parquet(f, columns=["d", "sp", "t"]) for f in sorted((DATA / "market").glob("*.parquet"))])
    d = d.merge(m, on=["d", "sp"])
    d["t"] = pd.to_datetime(d.t, utc=True).dt.tz_convert(None)
    out = {}
    for u, x in d.groupby("u"):
        s = x.drop_duplicates("t").set_index("t").mw.sort_index()
        s = s.reindex(pd.date_range(s.index[0], s.index[-1], freq="30min")).ffill(limit=4)
        out[u] = (s, s[s > 0].quantile(.995))
    return out


def chained_end(b, r):
    """Stated return at the first notice. Some companies split one outage into adjoining messages, so all messages for the unit that are live
    ten minutes after the first notice are joined while each keeps the unit under 50% and starts within 1 h of the previous end."""
    r = r[(r.eventType == "Production unavailability") & r.eventEndTime.notna() & r.eventStartTime.notna()]
    by = {u: x.sort_values(["publishTime", "revisionNumber"]) for u, x in r[r.u.isin(b.u.unique())].groupby("u")}
    out = []
    for u, pub, st, end in zip(b.u, b.publishTime, b.eventStartTime, b.eventEndTime):
        x = by[u]
        n = x.publishTime.searchsorted(pub + pd.Timedelta("10min"), side="right")
        x = x.iloc[max(0, n - 600):n]
        x = x[x.eventEndTime > st - pd.Timedelta("1h")].drop_duplicates("mrid", keep="last")
        x = x[(x.eventStatus == "Active") & (x.availableCapacity < .5 * x.normalCapacity)].sort_values("eventStartTime")
        for s, e in zip(x.eventStartTime, x.eventEndTime):
            if s <= end + pd.Timedelta("1h") and e > end:
                end = e
        out.append(end)
    return pd.Series(out, index=b.index)


if __name__ == "__main__":
    fl = fleet()
    r = notices()
    r["u"] = match(r, fl)
    print(len(r), "messages", r.mrid.nunique(), "ids", r.u.notna().mean().round(3), "matched to fleet")
    a = cases(r[r.u.notna() & (r.eventType == "Production unavailability")])
    big = a[(a.normalCapacity >= 100) & a.lost.ge(100) & (a.availableCapacity < .1 * a.normalCapacity)].copy()
    mel = limits(big.u.unique())
    big = big.join(actual_return(big, mel))
    big = big[big.down.notna()]
    big["joined_end"] = chained_end(big, r)
    a.to_parquet(DATA / "cases.parquet")
    big.to_parquet(DATA / "big.parquet")
    print(len(a), len(big), "joined longer:", (big.joined_end > big.eventEndTime + pd.Timedelta("1h")).mean().round(3))
