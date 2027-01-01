"""Daily paper trade of the combined strategy. Rules in rules.md. No order is sent.

python live.py            rebuild revisions and score finished days, then wait for 09:15 UK and record the next day's auction orders
python live.py --check    compare this code with the backtest on past days (needs MEGA_DATA from the study)
MEGA_LIVE                 where downloaded inputs are kept; they are not committed
"""
import glob, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f"{HERE}/..")
FOLDER = os.environ.get("MEGA_LIVE", f"{HERE}/../data/live")
os.makedirs(FOLDER, exist_ok=True)
os.environ.setdefault("DESK_LOG", f"{FOLDER}/downloads.log")
os.environ.setdefault("DESK_UNLOCK", "lead")
import numpy as np, pandas as pd
import auction as S, desk, fetch, model as M

C = json.load(open(f"{HERE}/../results/choices.json"))["settings"]
assert not C["s1"] and not C["s2"] and not C["gain"] and not C["adapt"] and C["memory"] == "mix", "live.py covers the chosen settings only"
MW, G, DAY, MIN = 10, M.G, pd.Timedelta(days=1), pd.Timedelta(minutes=1)
OPEN, CLOSE = pd.Timedelta(hours=9, minutes=16), pd.Timedelta(hours=9, minutes=50)
WAIT_FROM, WAIT_MAX = pd.Timedelta(hours=15), 5 * 3600       # start waiting this long before the window; one hosted job may wait five hours
SITE = f"{HERE}/../../docs/mega/data/live.json"


def now():
    return pd.Timestamp.now(tz=S.UK).tz_localize(None)


# ---------------------------------------------------------------- inputs
def inputs(end):
    """History once. A month's file is downloaded again unless it was made at least three days after the month ended."""
    for p in glob.glob(f"{FOLDER}/*_????????_????????.parquet"):
        done = pd.Timestamp(p[-16:-8]) + pd.offsets.MonthEnd(1) if pd.Timestamp(p[-16:-8]).day == 1 else pd.Timestamp(p[-16:-8]) + pd.offsets.MonthEnd(0)
        if pd.Timestamp(os.path.getmtime(p), unit="s") < done + 4 * DAY:
            os.remove(p)
    S.fetch(S.FIRST_DATA, end, FOLDER)
    S.solar_now(FOLDER)
    return S.table(FOLDER, end)


# ---------------------------------------------------------------- decisions
def order_book(H, day):
    """The price-volume curve of each hour, one row per price step. MW per 1 MW of limit."""
    day = pd.Timestamp(day)
    H = H[H.dd <= day]
    D = M.stage1(H, day, day)
    at, P = D["aux"], D["P"]
    b = np.clip((np.minimum.accumulate(P, axis=1) - M.LO) / (M.HI - M.LO), 0, 1)
    s = np.clip((np.minimum.accumulate(-P[:, ::-1], axis=1)[:, ::-1] - M.LO) / (M.HI - M.LO), 0, 1)
    r = M.risk(H).reindex(D["ix"]).fillna(0).to_numpy()[:, None]
    b, s = b * r, s * r
    s[at.tight.to_numpy()] = 0
    price = at.p7.to_numpy()[:, None] + G[None, :] * at.lev.to_numpy()[:, None]
    rows = [pd.DataFrame({"hour_utc": t, "side": n, "price": price[k][v[k] > 0], "mw": v[k][v[k] > 0]}) for k, t in enumerate(D["ix"]) for n, v in (("buy", b), ("sell", s))]
    return pd.concat(rows, ignore_index=True).round({"price": 4, "mw": 4}), len(D["ix"])


def fills(o, da):
    """MW per hour at the auction price: the volume wanted at the nearest step on the worse side of the price."""
    o = o.assign(da=da.reindex(pd.to_datetime(o.hour_utc)).to_numpy())
    b = o[(o.side == "buy") & (o.price >= o.da - 1e-3)].groupby("hour_utc").mw.max()
    s = o[(o.side == "sell") & (o.price <= o.da + 1e-3)].groupby("hour_utc").mw.max()
    return b.sub(s, fill_value=0.0).round(2)


def revision(H, qa, day):
    """Position after the revision, for the hours of `day`. The forecasts of the year before are remade to weight the three memories."""
    day = pd.Timestamp(day)
    H = H[H.dd <= day]
    X, lev = M.inputs2(H)
    E = [M.ridge(H, X, lev, max(day - 400 * DAY, pd.Timestamp("2022-04-01")), day, d) for d in (365, 730, 1500)]
    e, size = M.mix(H, E, lev), M.size2(H, lev)
    k = H.index[H.dd == day]
    return M.join(qa.reindex(k).fillna(0.0), e[k], C["full"], size[k]), e[k]


# ---------------------------------------------------------------- the day's work
def ready(H, day):
    d, m = H[H.dd == day], H[H.dd == day - DAY]
    f = int(d[["wind", "ndf", "sol", "ewind"]].notna().all(axis=1).sum())
    return f == len(d) and m.sip.notna().sum() >= 8 and m.da.notna().sum() >= len(m) - 1, (f, int(m.sip.notna().sum()), int(m.da.notna().sum()))


def record(day):
    """Record the orders of `day`. True once a file exists."""
    out, shut = f"{HERE}/orders/{day:%Y-%m-%d}.csv", day - DAY + CLOSE
    while not os.path.exists(out) and now() < shut:
        try:
            H = inputs(day)
            ok, n = ready(H, day)
            print(now(), "forecast hours, morning outcomes, auction hours:", n, flush=True)
            if ok or now() > shut - 12 * MIN:
                o, hours = order_book(H, day)
                if now() >= shut:
                    break
                if hours:
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    o.assign(fixed_at=str(now())[:19]).to_csv(out, index=False)
                    print("recorded", out, "hours with inputs:", hours, flush=True)
                    return True
        except Exception as e:                                       # a failed download must not end the wait
            print("retry after", repr(e)[:300], flush=True)
        time.sleep(60)
    return os.path.exists(out)


def settle():
    files = sorted(glob.glob(f"{HERE}/orders/*.csv"))
    last = now().normalize() - 2 * DAY
    done = [f[-14:-4] for f in files if pd.Timestamp(f[-14:-4]) <= last]
    rows, missed = [], []
    if done:
        first = pd.Timestamp(done[0])
        H = inputs(last)
        n = S._load(FOLDER, "sip", None).set_index("t").niv
        H["niv0"], H["niv1"] = n.reindex(H.index), n.reindex(H.index + 30 * MIN).to_numpy()
        f = fetch.final_half_hours(first - DAY, last).resample("h").agg(["mean", "count"])
        H["sipf"] = f["mean"].where(f["count"] == 2).reindex(H.index).where(H.sip.notna())
        os.makedirs(f"{HERE}/positions", exist_ok=True)
        for d in pd.date_range(first, last):
            name, g = f"{d:%Y-%m-%d}", H[H.dd == d]
            p = f"{HERE}/positions/{name}.csv"
            if name not in done:
                missed.append(name)
                rows += [dict(date=name, book=b, gross=0.0, impact=0.0, cost=0.0, net=0.0, mwh=0.0) for b in ("both", "auction", "flat")]
                continue
            if not os.path.exists(p):
                if g[["da", "mid", "sip"]].isna().any(axis=1).sum() > 2:
                    print("outcomes not complete yet", name)
                    break                                            # later days wait too, so that the ledger has no gaps
                qa = fills(pd.read_csv(f"{HERE}/orders/{name}.csv", parse_dates=["hour_utc"]), H.da).reindex(g.index).fillna(0.0)
                q2, e = revision(H, qa, d)
                pd.DataFrame({"auction_mw": qa * MW, "final_mw": q2 * MW, "expected_gap": e.round(2), "rebuilt_at": str(now())[:16]}).round(3).to_csv(p, index_label="hour_utc")
            z = pd.read_csv(p, index_col=0, parse_dates=True).reindex(g.index)
            qa, q2 = z.auction_mw / MW, z.final_mw / MW
            for b, q in (("both", q2), ("auction", qa), ("flat", qa * 0)):
                o = M.profit(g, qa, q, MW)[["gross", "impact", "cost", "net", "mwh"]].sum()
                rows.append(dict(date=name, book=b, **o.round(2)))
        pd.DataFrame(rows).to_csv(f"{HERE}/ledger.csv", index=False)
    page(rows, files, missed)


def page(rows, files, missed):
    s = {"updated": str(now())[:16], "first": files[0][-14:-4] if files else None, "latest_orders": files[-1][-14:-4] if files else None,
         "days": len(rows) // 3, "missed": missed, "dates": sorted({r["date"] for r in rows}), "books": {}}
    for b in ("both", "auction", "flat"):
        x = np.array([r["net"] for r in rows if r["book"] == b], float)
        s["books"][b] = {"net": round(float(x.sum())), "t": round(float(desk.nw_t(x)), 2) if len(x) >= 30 and x.std() > 0 else None, "daily": [round(float(v)) for v in x]}
    os.makedirs(os.path.dirname(SITE), exist_ok=True)
    json.dump(s, open(SITE, "w"), separators=(",", ":"))


def main():
    try:
        settle()
    except Exception as e:                                           # scoring can wait a day, the orders cannot
        print("scoring failed, tried again on the next run:", repr(e)[:500], flush=True)
    t0, t = time.monotonic(), now()
    day = t.normalize() + (DAY if t < t.normalize() + CLOSE else 2 * DAY)
    start, again = day - DAY + OPEN, False
    if not os.path.exists(f"{HERE}/orders/{day:%Y-%m-%d}.csv") and start - t < WAIT_FROM:
        inputs(now().normalize())                                    # history first, so that little is left to download in the window
        while now() < start and time.monotonic() - t0 < WAIT_MAX:
            time.sleep(30)
        if now() < start:
            again = True                                             # the workflow starts another run, which goes on waiting
        else:
            record(day)
        settle_files = sorted(glob.glob(f"{HERE}/orders/*.csv"))
        if settle_files and os.path.exists(SITE):
            s = json.load(open(SITE)); s.update(first=settle_files[0][-14:-4], latest_orders=settle_files[-1][-14:-4], updated=str(now())[:16])
            json.dump(s, open(SITE, "w"), separators=(",", ":"))
    if "GITHUB_OUTPUT" in os.environ:
        open(os.environ["GITHUB_OUTPUT"], "a").write(f"again={str(again).lower()}\n")
    if start <= now() < day - DAY + CLOSE + pd.Timedelta("1h") and not os.path.exists(f"{HERE}/orders/{day:%Y-%m-%d}.csv"):
        sys.exit(f"no orders recorded for {day:%Y-%m-%d}")           # a missed day must show as a failed run


# ---------------------------------------------------------------- check against the backtest
def check():
    B = pd.read_parquet(f"{fetch.DATA}/hours_score.parquet")
    H = S.table(f"{fetch.DATA}/new", "2026-12-23")
    for d in ("2025-03-30", "2025-10-26", "2026-02-11", "2026-10-25", "2026-12-03", "2026-12-23"):     # three are clock changes
        d = pd.Timestamp(d)
        J = H[H.dd <= d].copy()
        J.loc[J.dd == d, ["da", "mid", "sip", "niv", "windo", "nimp", "gas", "dem"]] = np.nan             # the order book must not need the day itself
        o, n = order_book(J, d)
        k = H.index[H.dd == d]
        qa = fills(o, H.da).reindex(k).fillna(0.0)
        q2, _ = revision(H, B.qa.reindex(k), d)
        a, b = (qa - B.qa[k]).abs().max(), (q2 - B.q2[k]).abs().max()
        print(f"{d:%Y-%m-%d} hours {n} largest difference, MW per MW: auction {a:.3f} revision {b:.3f}", flush=True)
        assert a <= .011 and b <= .011


if __name__ == "__main__":
    check() if "--check" in sys.argv else main()
