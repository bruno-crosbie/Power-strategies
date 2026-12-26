"""Company scores: how long after a breakdown the notice came, and how the first stated return compared with the real one. Writes docs/plants/data/notices.json."""
import json

import numpy as np
import pandas as pd

from fetch import DATA, HERE
from model import fleet
from outages import cause, match, notices
from profiles import rnd

RES, OUT = HERE / "results", HERE.parent / "docs/plants/data"
MIN = 30


def trip_notices(r, fl):
    """For each metered trip of a 100 MW+ unit, the first outage message for that unit whose stated start is within 3 h of the trip."""
    t = pd.read_csv(RES / "trips.csv", parse_dates=["t"])
    t = t[(t.cap >= 100) & ~t.u.str.startswith("2__")].copy()
    r = r[r.u.isin(t.u.unique()) & (r.eventType == "Production unavailability")]
    by = {u: x.sort_values("publishTime") for u, x in r.groupby("u")}
    out = []
    for u, a in zip(t.u, t.t):
        x = by.get(u)
        if x is None:
            out.append((np.nan, None, None))
            continue
        # metered data is per half-hour, so the trip happened at some point in the half-hour before t or in the one starting at t
        a = a - pd.Timedelta("30min")
        q = x[(x.publishTime > a - pd.Timedelta("1h")) & (x.publishTime < a + pd.Timedelta("48h")) & ((x.eventStartTime - a).abs() < pd.Timedelta("3h"))]
        q = q[q.availableCapacity < .9 * q.normalCapacity]
        out.append(((q.publishTime.iloc[0] - q.eventStartTime.iloc[0]).total_seconds() / 60, q.cause.iloc[0], q.publishTime.iloc[0]) if len(q) else (np.nan, None, None))
    t["delay"], t["cause"], t["pub"] = zip(*out)
    t["cause"] = [cause(c) if c else None for c in t.cause]
    return t


if __name__ == "__main__":
    fl = fleet()
    r = notices()
    r["u"] = match(r, fl)
    t = trip_notices(r, fl)
    t.to_csv(RES / "trips_with_notices.csv", index=False)
    s = pd.read_parquet(DATA / "sample.parquet")
    s["late"], s["early"] = s.actual_h > 1.1 * s.stated_h + 1, s.actual_h < .9 * s.stated_h - 1
    s["extra"] = s.actual_h - s.stated_h
    g, h = s.groupby("owner"), t.groupby("owner")
    c = pd.DataFrame(dict(outages=g.size(), late=g.late.mean(), early=g.early.mean(), ratio=np.exp(g.y.median()), stated=g.stated_h.median(), actual=g.actual_h.median(), late_by=s[s.late].groupby("owner").extra.median(),
                          units=g.u.nunique(), late1=s[s.publishTime.dt.year < 2023].groupby("owner").late.mean(), late2=s[s.publishTime.dt.year >= 2023].groupby("owner").late.mean()))
    c = c[c.outages >= MIN].join(pd.DataFrame(dict(trips=h.size(), found=h.delay.count(), delay=h.delay.median(), over60=h.delay.apply(lambda x: (x.dropna() > 60).mean()))))
    c.round(3).to_csv(RES / "companies.csv")
    st = pd.DataFrame(dict(n=s.groupby("station").size(), late=s.groupby("station").late.mean(), ratio=np.exp(s.groupby("station").y.median()), actual=s.groupby("station").actual_h.median(), owner=s.groupby("station").owner.first()))
    ca = s.groupby("cause_group").agg(n=("late", "size"), late=("late", "mean"), stated=("stated_h", "median"), actual=("actual_h", "median"))
    bands = [2, 6, 12, 24, 48, 96, 240, 1441]
    s["b"] = pd.cut(s.stated_h, bands, right=False, labels=False)
    q = (s.actual_h / s.stated_h).groupby(s.b).quantile([.25, .5, .75, .9]).unstack()
    mth = s.groupby(s.publishTime.dt.strftime("%Y")).agg(n=("late", "size"), late=("late", "mean"))
    test = json.loads((RES / "return_test.json").read_text())
    rows = [dict(company=i, **{k: (None if v != v else v) for k, v in x.items()}) for i, x in c.to_dict("index").items()]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "notices.json").write_text(json.dumps(rnd(dict(
        messages=len(r), ids=int(r.mrid.nunique()), outages=len(s), late=float(s.late.mean()), early=float(s.early.mean()), companies=rows,
        stations=[[i, x.owner, int(x.n), x.late, x.ratio, x.actual] for i, x in st[st.n >= MIN].sort_values("late").iterrows()],
        causes=[[i, int(x.n), x.late, x.stated, x.actual] for i, x in ca.sort_values("n", ascending=False).iterrows()], stated_bands=[[bands[i], *q.loc[i]] for i in q.index],
        years=[[i, int(x.n), x.late] for i, x in mth.iterrows()], test=test,
        trips=dict(n=len(t), found=int(t.delay.count()), median=float(t.delay.median()), over60=float((t.delay.dropna() > 60).mean()))), 3), separators=(",", ":")))
    pd.set_option("display.width", 250)
    print(c.round(2).to_string()); print(ca.round(2).to_string()); print(q.round(2).to_string())
    print(len(t), t.delay.describe(percentiles=[.1, .5, .9]).round(0).to_dict()); print(st[st.n >= 60].round(2).sort_values("late").to_string())
