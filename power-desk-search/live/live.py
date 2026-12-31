"""Daily paper trade of the GB auction to cash-out rule. Rules in rules.md. No order is sent.

python live.py            score finished days, then fix tomorrow's orders if the time is between 09:15 and 09:50 UK
WAIT=1                    if started up to 5 h 20 min early, wait until 09:16 (used by the scheduled job)
FOLDER                    where downloaded inputs are kept; they are not committed
"""
import glob, json, os, sys, time
os.environ.setdefault("DESK_UNLOCK", "lead")
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.environ.get("FOLDER", "/home/user/desk/gb_live")
os.makedirs(FOLDER, exist_ok=True)
os.environ.setdefault("DESK_LOG", f"{FOLDER}/downloads.log")
sys.path[:0] = [f"{HERE}/../gb", f"{HERE}/../common", f"{HERE}/../phase2/gb"]
import desk, strategy as S, forward as W

BOOKS, FIRST = ("frozen", "A", "late"), pd.Timestamp("2026-12-27")
OPEN, CLOSE = pd.Timedelta(hours=9, minutes=15), pd.Timedelta(hours=9, minutes=50)
SITE = f"{HERE}/../../docs/power-desk/data/live.json"


def now():
    return pd.Timestamp.now(tz=S.UK).tz_localize(None)


def inputs(day):
    """History once, the last five weeks afresh each time: a part-month file would otherwise be taken as complete."""
    for p in glob.glob(f"{FOLDER}/*_????????_????????.parquet"):
        if pd.Timestamp(p[-16:-8]) >= now().normalize() - pd.Timedelta(days=35):
            os.remove(p)
    S.fetch(S.FIRST_DATA, day, FOLDER)
    S.solar_now(FOLDER)
    return S.table(FOLDER, day), W.final_price("2021-09-01", now().normalize() - pd.Timedelta(days=1), FOLDER)


def make(H, fin, day):
    H = H[H.dd <= day]
    week = pd.Timedelta(days=7)
    a = S.orders(H, day - week, day)
    rows = []
    for book, o in (("frozen", a[a.dd == day]), ("late", a[a.dd == day - week].pipe(lambda x: x.set_axis(x.index + week)))):
        for side in ("buy", "sell"):
            rows.append(pd.DataFrame({"hour_utc": o.index, "book": book, "side": side, "price": o["p_" + side].to_numpy(), "mw": o["size"].to_numpy()}))
    ix, price, buy, sell = W.curve(H, fin.reindex(H.index).where(H.sip.notna()), day)
    for k, t in enumerate(ix):
        for side, v in (("buy", buy[k]), ("sell", sell[k])):
            keep = v > 0
            rows.append(pd.DataFrame({"hour_utc": t, "book": "A", "side": side, "price": price[k][keep], "mw": v[keep].round(3)}))
    return pd.concat(rows, ignore_index=True).dropna(subset=["price"])


def ready(H, day):
    """Hours of the day with every forecast present, and the last morning hour of outcomes."""
    f = H[H.dd == day][["wind", "ndf", "sol", "ewind"]].notna().all(axis=1).sum()
    m = H.loc[H.dd == day - pd.Timedelta(days=1)]
    return int(f), int(m.sip.notna().sum()), int(m.da.notna().sum())


def fix(day):
    out = f"{HERE}/orders/{day:%Y-%m-%d}.csv"
    if os.path.exists(out):
        return print("already fixed", out)
    shut = day - pd.Timedelta(days=1) + CLOSE
    while True:
        H, fin = inputs(day)
        r = ready(H, day)
        print(now(), "forecast hours, morning outcomes, auction hours:", r, flush=True)
        n_day = int((H.dd == day).sum())
        if (r[0] == n_day and r[1] >= 8 and r[2] >= n_day - 1) or now() > shut - pd.Timedelta(minutes=12):
            break
        time.sleep(120)
    o = make(H, fin, day).assign(fixed_at=str(now())[:19])
    if now() >= shut:
        return print("too late: the auction has closed, nothing recorded")
    os.makedirs(f"{HERE}/orders", exist_ok=True)
    o.to_csv(out, index=False)
    print("recorded", out, o.groupby("book").size().to_dict())


def score():
    files = [f for f in sorted(glob.glob(f"{HERE}/orders/*.csv")) if pd.Timestamp(f[-14:-4]) <= now().normalize() - pd.Timedelta(days=2)]
    rows = []
    if files:
        last = pd.Timestamp(files[-1][-14:-4])
        H, fin = inputs(last)
        done = {f[-14:-4] for f in files}
        for d in pd.date_range(FIRST, last):                     # a day without a file counts as zero
            q = W.fills(pd.read_csv(f"{HERE}/orders/{d:%Y-%m-%d}.csv", parse_dates=["hour_utc"]), H.da) if f"{d:%Y-%m-%d}" in done else None
            for b in BOOKS:
                v = pd.Series(dtype=float) if q is None else q[q.index.get_level_values(0) == b].droplevel(0)
                p, a = fin.reindex(v.index), H.da.reindex(v.index)
                v = v.where(p.notna() & a.notna(), 0.0)
                g, m = float((v * (p - a)).sum()), float(v.abs().sum())
                rows.append(dict(date=f"{d:%Y-%m-%d}", book=b, mwh=round(m, 2), gross=round(g, 2), cost=round(S.C_DA * m, 2), net=round(g - S.C_DA * m, 2)))
        pd.DataFrame(rows).to_csv(f"{HERE}/ledger.csv", index=False)
    s = {"updated": str(now())[:16], "first": f"{FIRST:%Y-%m-%d}", "orders": len(glob.glob(f"{HERE}/orders/*.csv")), "days": len(rows) // len(BOOKS), "books": {}}
    for b in BOOKS:
        x = np.array([r["net"] for r in rows if r["book"] == b]); c = x.cumsum()
        s["books"][b] = dict(net=round(float(x.sum()), 2), t=None if len(x) < 30 else round(float(desk.nw_t(x)), 2),
                             drawdown=round(float((np.maximum.accumulate(np.maximum(c, 0)) - c).max()), 2) if len(x) else 0.0, path=[round(float(v), 1) for v in c])
    os.makedirs(os.path.dirname(SITE), exist_ok=True)
    json.dump(s, open(SITE, "w"))


if __name__ == "__main__":
    if os.environ.get("SKIP_SCORE") != "1":
        score()
    t = now()
    start = t.normalize() + OPEN + pd.Timedelta(minutes=1)
    if pd.Timedelta(0) < start - t < pd.Timedelta(hours=5, minutes=20) and os.environ.get("WAIT") == "1":  # a hosted job may run six hours at most
        inputs(t.normalize())                                    # fill the history before the window opens
        while now() < start:
            time.sleep(20)
    if t.normalize() + OPEN <= now() < t.normalize() + CLOSE:
        fix(t.normalize() + pd.Timedelta(days=1))
    else:
        print("outside the order window", now())
