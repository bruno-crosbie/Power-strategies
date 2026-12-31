"""GB auction to cash-out, forward paper test (rule in forward.md).

python forward.py orders 2026-12-27 [folder]   run between 09:15 and 09:45 UK time the day before; writes orders/2026-12-27.csv
python forward.py score [folder]               scores every order file whose delivery day has a system price; writes ledger.csv

Four books are written every day: `frozen` (the first-phase rule), `A` (graded curve), `B` (A trained on all years since 2016) and `late` (the frozen orders of
the same hours seven days before, a control). B reads <folder>/older.parquet, built by code/make_older.py from public files.
Needs DESK_UNLOCK=lead for dates in 2026 and later. Orders are never rewritten once a file exists.
"""
import json, os, sys, datetime as dt
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "gb"))
import strategy as S
import desk
G, LO, HI = S.GRID, 1.0, 4.0
BVP = S.ELX + "market-reports/best-view-prices/stream?fromDate={:%Y-%m-%d}&toDate={:%Y-%m-%d}"


def final_price(a, b, folder):
    """Best available settlement run by hour. The last 14 months are read again each time, because later runs replace earlier ones."""
    out = []
    for m in pd.date_range(pd.Timestamp(a).replace(day=1), b, freq="MS"):
        e = min(m + pd.offsets.MonthEnd(0), pd.Timestamp(b))
        p = f"{folder}/bvp_{m:%Y%m}.parquet"
        if not os.path.exists(p) or m > pd.Timestamp(b) - pd.Timedelta(days=430):
            d = pd.DataFrame(json.loads(desk.get(BVP.format(m, e), region="gb")))
            if d.empty:
                continue
            d.to_parquet(p)
        out.append(pd.read_parquet(p))
    d = pd.concat(out)
    t = pd.DatetimeIndex(pd.to_datetime(d.settlementDate)).tz_localize(S.UK).tz_convert("UTC").tz_localize(None) + pd.to_timedelta((d.settlementPeriod.astype(int) - 1) * 30, unit="min")
    s = pd.Series(d.systemSellPrice.to_numpy(float), pd.DatetimeIndex(t))
    return s[~s.index.duplicated()].sort_index().resample("h").mean()


def risk(H):
    """Normal over current spread of system price minus auction price by four-hour block, at most 1. Uses days to D-2."""
    bl = ((H.hr + 1) % 24) // 4
    cap = 3 * H.da.rolling(168, min_periods=72).mean().clip(lower=20)
    w = (H.sip - H.da).abs().clip(upper=cap).groupby([H.dd, bl]).mean().unstack()
    s = w.rolling(120, min_periods=60).mean().shift(2)
    r = (s.rolling(365, min_periods=120).median() / s).clip(upper=1)
    return pd.Series(r.stack().reindex(pd.MultiIndex.from_arrays([H.dd, bl])).to_numpy(), H.index)


def curve(H, target, day, days=1500, scale=None):
    """Versions A and B: MW wanted at each grid price, as two monotone price-volume curves."""
    day = pd.Timestamp(day)
    X, aux = S.features_a(H)
    Xp = S._with_price(X, aux, H.da)
    y = {"sip": (target - H.da) / aux.lev, "bl": ((target + H.mid) / 2 - H.da) / aux.lev}
    known = X.drop(columns=["p", "pk_p"]).notna().all(axis=1) & aux[["lev", "p7"]].notna().all(axis=1)
    m = day.replace(day=1)
    tr = known & y["bl"].notna() & (H.dd < m - pd.Timedelta(days=2)) & (H.dd >= m - pd.Timedelta(days=days))
    te = known & (H.dd == day)
    R = [S._Ridge().fit(Xp[tr], y[k][tr].clip(-1, 1).to_numpy()) for k in ("sip", "bl")]
    T = S._gbm(Xp[tr], y["bl"][tr].clip(-1, 1).to_numpy())
    Xt, at = X[te], aux[te]
    P = np.empty((te.sum(), len(G)))
    for j, g in enumerate(G):
        Z = Xt.copy()
        Z["p"], Z["pk_p"] = g, g * at.pk
        P[:, j] = (np.mean([k.predict(Z) for k in R], axis=0) + np.mean([k.predict(Z) for k in T], axis=0)) / 2
    P *= at.lev.to_numpy()[:, None]
    r = (risk(H) if scale is None else scale.reindex(H.index))[te].fillna(0).to_numpy()[:, None]
    buy = np.clip((np.minimum.accumulate(P, axis=1) - LO) / (HI - LO), 0, 1) * r
    sell = np.clip((np.minimum.accumulate(-P[:, ::-1], axis=1)[:, ::-1] - LO) / (HI - LO), 0, 1) * r
    sell[at.tight.to_numpy()] = 0
    price = at.p7.to_numpy()[:, None] + G[None, :] * at.lev.to_numpy()[:, None]
    return Xt.index, price.round(2), buy.round(2), sell.round(2)


def orders(day, folder):
    day = pd.Timestamp(day)
    out = f"{HERE}/orders/{day:%Y-%m-%d}.csv"
    if os.path.exists(out):
        return print("already fixed:", out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    now = pd.Timestamp.now(tz=S.UK)
    S.fetch((day - pd.Timedelta(days=1)).replace(day=1) - pd.offsets.MonthBegin(1), day, folder)
    H = S.table(folder, day)
    make(H, final_price("2021-09-01", day - pd.Timedelta(days=1), folder), day, folder).assign(fixed_at=str(now)[:19]).to_csv(out, index=False)
    print("written", out, "late" if now >= (day - pd.Timedelta(days=1) + pd.Timedelta(hours=9, minutes=50)).tz_localize(S.UK) else "in time")


def longer(H, fin, folder):
    """The table with the older years in front. The older target column `sip_final` holds the final settlement price."""
    O = pd.read_parquet(f"{folder}/older.parquet")
    ix = pd.date_range(O.index[0], H.index[-1], freq="h")
    Z = pd.concat([O.drop(columns="sip_final"), H]).reindex(ix)
    loc = ix.tz_localize("UTC").tz_convert(S.UK)
    Z["hr"], Z["dd"] = loc.hour, (loc.tz_localize(None) + pd.Timedelta(hours=1)).normalize()
    Z["pos"] = Z.groupby("dd").cumcount()
    return Z, pd.concat([O.sip_final, fin.reindex(H.index)]).reindex(ix)


def make(H, fin, day, folder):
    H = H[H.dd <= day]
    a = S.orders(H, day - pd.Timedelta(days=7), day)
    f, l = a[a.dd == day], a[a.dd == day - pd.Timedelta(days=7)]
    rows = []
    for book, o in (("frozen", f), ("late", l.set_axis(l.index + pd.Timedelta(days=7)))):
        rows.append(pd.DataFrame({"hour_utc": o.index, "book": book, "side": "buy", "price": o.p_buy.to_numpy(), "mw": o["size"].to_numpy()}))
        rows.append(pd.DataFrame({"hour_utc": o.index, "book": book, "side": "sell", "price": o.p_sell.to_numpy(), "mw": o["size"].to_numpy()}))
    fin = fin.reindex(H.index).where(H.sip.notna())
    Z, zf = longer(H, fin, folder)
    for book, c in (("A", curve(H, fin, day)), ("B", curve(Z, zf, day, 3500, risk(H)))):
        for k, t in enumerate(c[0]):                             # one row per step: volume wanted at or below (buy), at or above (sell) this price
            for side, v in (("buy", c[2][k]), ("sell", c[3][k])):
                keep = v > 0
                rows.append(pd.DataFrame({"hour_utc": t, "book": book, "side": side, "price": c[1][k][keep], "mw": v[keep]}))
    return pd.concat(rows, ignore_index=True).dropna(subset=["price"])


def fills(o, da):
    """MW per hour and book at the published auction price."""
    o = o.assign(da=da.reindex(pd.to_datetime(o.hour_utc)).to_numpy())
    b = o[(o.side == "buy") & (o.da <= o.price)].groupby(["book", "hour_utc"]).mw.max()
    s = o[(o.side == "sell") & (o.da >= o.price)].groupby(["book", "hour_utc"]).mw.max()
    return b.sub(s, fill_value=0.0)


def score(folder):
    fs = sorted(os.listdir(f"{HERE}/orders"))
    a, b = pd.Timestamp(fs[0][:10]), min(pd.Timestamp(fs[-1][:10]), pd.Timestamp.now().normalize() - pd.Timedelta(days=2))
    S.fetch(a.replace(day=1), b, folder)
    H, fin, out = S.table(folder, b), final_price(a, b, folder), []
    for f in fs:
        d = pd.Timestamp(f[:10])
        if d > b:
            continue
        q = fills(pd.read_csv(f"{HERE}/orders/{f}", parse_dates=["hour_utc"]), H.da)
        for book in ("frozen", "A", "B", "late"):
            v = q[q.index.get_level_values(0) == book].droplevel(0)
            v = v.where(fin.reindex(v.index).notna() & H.da.reindex(v.index).notna(), 0.0)
            out.append(dict(date=f[:10], book=book, mwh=v.abs().sum(), gross=(v * (fin.reindex(v.index) - H.da.reindex(v.index))).sum(), cost=S.C_DA * v.abs().sum()))
    L = pd.DataFrame(out)
    L["net"] = L.gross - L.cost
    L.round(2).to_csv(f"{HERE}/ledger.csv", index=False)
    for book, x in L.groupby("book"):
        n = x.net.to_numpy()
        c = n.cumsum()
        print(book, "days", len(n), "net", round(n.sum()), "t", round(desk.nw_t(n), 2), "drawdown", round((np.maximum.accumulate(np.maximum(c, 0)) - c).max()))


if __name__ == "__main__":
    folder = sys.argv[-1] if os.path.isdir(sys.argv[-1]) else "/home/user/desk/gb_forward"
    os.makedirs(folder, exist_ok=True)
    orders(sys.argv[2], folder) if sys.argv[1] == "orders" else score(folder)
