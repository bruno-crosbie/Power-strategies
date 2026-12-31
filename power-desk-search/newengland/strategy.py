"""New England FTR desk: small price-limited bids in the monthly FTR auctions.

fetch(start, end, data_dir)      raw auction files and day-ahead congestion through desk.get
positions(data_dir, start, end)  orders per strategy, fixed at each auction's close
run(data_dir, start, end)        monthly gross, cost, mwh per strategy

An FTR bought from source to sink pays (sink congestion - source congestion) summed over the
class hours of the month, and costs (sink node clearing price - source node clearing price).
Everything used for the auction held in month A was public by the 5th of A (bids close 8th-19th):
awards and clearing prices of auctions up to A-1's file posting, day-ahead congestion to the 5th.
Label used below: the auction "for month M" (file month M) closes in M-1.
"""
import glob, io, os, sys, threading, warnings
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import desk

ISO = "https://www.iso-ne.com/"
PAGE = ISO + "isoexpress/web/reports/auctions/-/tree/auction-results-ftr"
DALMP = ISO + "static-transform/csv/histRpts/da-lmp/WW_DALMP_ISO_{}.csv"
HUB, FIRST_AUCTION, FIRST_DAY = 4000, "2019-10", "2019-06-01"
FEE_BID, FEE_CLEAR = 3.87023, 6.17635      # tariff Section IV.A, Schedule 2, per bid and per cleared bid
SLIP_ABS, SLIP_REL = 1.0, 0.10             # own price impact added to every fill, $/MW and share of |price|
RISK, CAP, SDMIN = 300.0, 10.0, 20.0       # $ of 12-month payout deviation per path, MW cap, floor on deviation
TOP, MIN_MONTHS, MIN_T, MIN_BIDS = 4, 9, 1.5, 15
FWD = 0.5                                  # forward orders at half size: about 15% of what the whole market buys there
CORR = 0.7
MON = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
CLS = ("ONPEAK", "OFFPEAK")

# ---------------------------------------------------------------- download

def _nerc(y):
    ts = lambda m, d: pd.Timestamp(y, m, d) + pd.Timedelta(days=int(pd.Timestamp(y, m, d).weekday() == 6))
    pick = lambda a, b, w: [d for d in pd.date_range(f"{y}-{a}", f"{y}-{b}") if d.weekday() == w]
    return {ts(1, 1), ts(7, 4), ts(12, 25), pick("05-25", "05-31", 0)[-1], pick("09-01", "09-07", 0)[0],
            pick("11-22", "11-28", 3)[0]}


def class_sums(he, node, mcc, d):
    """one day of hourly congestion -> on-peak (weekday, not NERC holiday, HE08-23) and off-peak sums per node"""
    h = pd.Series(he).astype(str).str.replace("X", "").str.strip().astype(int).values
    on = (h >= 8) & (h <= 23) & (d.weekday() < 5 and d not in _nerc(d.year))
    out = [pd.Series(mcc[m]).groupby(node[m]).sum().rename_axis("id").rename("v").reset_index().assign(cls=c)
           for c, m in (("ONPEAK", on), ("OFFPEAK", ~on)) if m.any()]
    return pd.concat(out).assign(v=lambda x: x.v.astype("float32"))


def fetch(start, end, data_dir):
    """auction files with file month in [start, end] and congestion days in [start, end]; resumable"""
    start, end = max(pd.Timestamp(start), pd.Timestamp(FIRST_DAY)), pd.Timestamp(end)
    os.makedirs(f"{data_dir}/ftr", exist_ok=True); os.makedirs(f"{data_dir}/mcc", exist_ok=True)
    seen, parse = threading.local(), threading.Lock()

    def auction(job):
        kind, m = job
        p = f"{data_dir}/ftr/{kind}_{m.strftime('%Y%m')}.csv"
        if os.path.exists(p):
            return
        if not getattr(seen, "ok", False):      # the site hands its download cookie out on this page
            desk.get(PAGE); seen.ok = True
        name = "ftrauctionclearingprices" if kind == "cp" else "ftrauctionresults"
        desk.get(f"{ISO}transform/csv/{name}?type=monthly&month={m.strftime('%Y%m')}", p)

    def day(d):
        p = f"{data_dir}/mcc/{d:%Y%m%d}.parquet"
        if os.path.exists(p):
            return
        raw = desk.get(DALMP.format(f"{d:%Y%m%d}"))
        if raw is None:
            return
        with parse:
            x = pd.read_csv(io.BytesIO(raw), skiprows=6, header=None, names=range(10), dtype=str, usecols=[0, 2, 3, 8])
            x = x[x[0] == "D"]
            class_sums(x[2].values, x[3].astype(int).values, x[8].astype("float32").values, d).to_parquet(p + ".tmp")
            os.replace(p + ".tmp", p)

    months = [m for m in pd.period_range(start, end, freq="M") if m >= pd.Period(FIRST_AUCTION)]
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(auction, [(k, m) for m in months for k in ("cp", "res")]))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(day, pd.date_range(start, end)))

# ---------------------------------------------------------------- load

def _rows(path, names):
    x = pd.read_csv(path, skiprows=6, header=None, names=names, dtype=str, on_bad_lines="skip")
    x = x[x.t == "D"].drop(columns="t")
    a = x.auc.str.split(expand=True)
    x["am"] = pd.PeriodIndex(a[1] + "-" + a[0].map(MON).astype(str).str.zfill(2), freq="M")
    x["pm"] = pd.PeriodIndex(a[1] + "-" + a[2].map(MON).astype(str).str.zfill(2), freq="M")
    return x


class Data:
    """day_cut / auction_cut drop everything later, for the leak test"""
    def __init__(self, data_dir, end, day_cut=None, auction_cut=None):
        end = pd.Timestamp(end); last = pd.Period(auction_cut or end, "M")
        ok = lambda p: FIRST_AUCTION.replace("-", "") <= p[-10:-4] <= last.strftime("%Y%m") and os.path.getsize(p) > 2000
        cp = pd.concat([_rows(p, ["t", "auc", "cls", "id", "name", "type", "px"]) for p in sorted(glob.glob(f"{data_dir}/ftr/cp_*.csv")) if ok(p)])
        r = pd.concat([_rows(p, ["t", "auc", "cid", "cust", "src", "srcn", "st", "snk", "snkn", "kt", "bs", "cls", "mw", "px"])
                       for p in sorted(glob.glob(f"{data_dir}/ftr/res_*.csv")) if ok(p)])
        cp["id"] = cp.id.astype(float).astype(int); cp["px"] = cp.px.astype(float)
        for c in ("src", "snk"): r[c] = r[c].astype(float).astype(int)
        for c in ("mw", "px"): r[c] = r[c].astype(float)
        self.price = cp.groupby(["am", "pm", "cls", "id"]).px.first().unstack("id")
        # paths sourced or sunk at the New York interface are left out: importers hedge there and one line sets the result
        self.awards = r[~r.srcn.str.contains("ROSETON") & ~r.snkn.str.contains("ROSETON")]
        cut = min(pd.Timestamp(day_cut or end), end)
        f = [p for p in sorted(glob.glob(f"{data_dir}/mcc/*.parquet")) if p[-16:-8] <= cut.strftime("%Y%m%d")]
        d = pd.concat([pd.read_parquet(p).assign(d=pd.Timestamp(p[-16:-8])) for p in f])
        self.daily = {c: g.pivot(index="d", columns="id", values="v") for c, g in d.groupby("cls")}
        n = {pd.Period(k, "M"): v for k, v in pd.Series(1, sorted(d.d.unique())).groupby(lambda t: t.strftime("%Y-%m")).sum().items()}
        self.full = {m for m, k in n.items() if k == m.days_in_month}
        d["m"] = d.d.dt.to_period("M")
        self.month = d[d.m.isin(self.full)].groupby(["m", "cls", "id"]).v.sum().unstack("id").astype(float)

    @staticmethod
    def path(table, key, s, t):
        if key not in table.index:
            return np.full(len(s), np.nan)
        r = table.loc[key]
        return r.reindex(t).values - r.reindex(s).values

# ---------------------------------------------------------------- decisions

def specialists(D, M):
    """firms with the best t-statistic on their own past prompt-month awards, payouts known to M-2"""
    if not hasattr(D, "pnl"):
        a = D.awards[D.awards.am == D.awards.pm]
        parts = [g.assign(pay=D.path(D.month, (m, c), g.src.values, g.snk.values)) for (m, c), g in a.groupby(["pm", "cls"]) if m in D.full]
        a2 = pd.concat(parts); sign = np.where(a2.bs == "BUY", 1, -1)
        a2["pnl"] = sign * a2.mw * (a2.pay - a2.px)
        D.pnl = a2.pivot_table(index="pm", columns="cid", values="pnl", aggfunc="sum")
        D.nbuy = a[a.bs == "BUY"].groupby(["pm", "cid"]).size().unstack()
    h, n = D.pnl[D.pnl.index <= M - 2], D.nbuy[D.nbuy.index <= M - 1]
    t = {}
    for c in h:
        x = h[c].dropna()
        if len(x) >= MIN_MONTHS and c in n and n[c].median() >= MIN_BIDS and h[c].iloc[-6:].notna().any():
            t[c] = desk.nw_t(x, 1)
    return [c for c, v in sorted(t.items(), key=lambda z: (-z[1], z[0]))[:TOP] if v > MIN_T]


def _history(D, M, c, g):
    s, t = g.src.values, g.snk.values
    H = np.array([D.path(D.month, (M - k, c), s, t) for k in range(2, 14)])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return g.assign(m12=np.nanmean(H, 0), sd=np.maximum(np.nan_to_num(np.nanstd(H, 0)), SDMIN), neg=(H < -1).mean(0))


def _one_per_cluster(D, M, c, g, score):
    """keep the best path of every group whose daily payouts over the past year move together"""
    if not len(g):
        return g
    g = g.assign(o=score).sort_values(["o", "src", "snk"], ascending=[False, True, True])
    cut = (M - 1).to_timestamp() + pd.Timedelta(days=4)
    W = D.daily[c].loc[cut - pd.Timedelta(days=364):cut]
    Z = (W.reindex(columns=g.snk).fillna(0).values - W.reindex(columns=g.src).fillna(0).values)
    Z = np.sign(Z) * np.log1p(np.abs(Z) / 5); nrm = np.sqrt((Z ** 2).sum(0)); Z = Z / np.where(nrm > 1e-3, nrm, 1)
    keep = []
    for i in range(len(g)):
        if not keep or (Z[:, i] @ Z[:, keep]).max() <= CORR:
            keep.append(i)
    return g.iloc[keep]


def _shadow(D, M):
    """repeat the buys the specialists were awarded in last month's prompt auction; limit = last price plus room"""
    sp = specialists(D, M)
    a = D.awards; a = a[(a.am == M - 1) & (a.pm == M - 1) & (a.bs == "BUY") & a.cid.isin(sp)]
    out = []
    for c, g in a[["src", "snk", "cls"]].drop_duplicates().groupby("cls"):
        g = _history(D, M, c, g); g["last"] = D.path(D.price, (M - 1, M - 1, c), g.src.values, g.snk.values)
        g = g[g["last"].notna()]
        g = _one_per_cluster(D, M, c, g, ((g.m12 - g["last"]) / (g.sd + 20)).clip(-3, 3).fillna(-3))
        out.append(g.assign(limit=g["last"] + .5 * g["last"].abs() + 5, ref=g["last"], rule="shadow"))
    return out


def _paid_before(D, M, pm):
    """paths awarded to anyone in the last six prompt auctions that paid over the past year;
    limit = 75% of the past year's average payout; pm = M is the prompt month, pm > M a later month"""
    a = D.awards; a = a[(a.am == a.pm) & (a.am >= M - 6) & (a.am <= M - 1) & (a.bs == "BUY")]
    out, prev = [], pm if pm > M else M - 1      # last price seen for the same month, or last prompt price
    for c, g in a[["src", "snk", "cls"]].drop_duplicates().groupby("cls"):
        g = _history(D, M, c, g); g["last"] = D.path(D.price, (M - 1, prev, c), g.src.values, g.snk.values)
        g = g[(g.m12 > 10) & (g.neg <= .25) & g["last"].notna()]
        g = _one_per_cluster(D, M, c, g, ((g.m12 - g["last"]) / (g.sd + 20)).clip(-3, 3))
        out.append(g.assign(limit=.75 * g.m12, ref=g["last"], rule="history" if pm == M else "forward"))
    return out


def _size(g):
    return (RISK / np.maximum(g.sd, .5 * g.ref.abs())).clip(upper=CAP).round(1)


def _orders(D, start, end):
    """prompt orders for months in range, and orders for the same months in the earlier auctions of the year"""
    first, last = pd.Period(start, "M"), pd.Period(end, "M"); P, F, held = [], [], {}
    for M in pd.period_range(max(first - 11, pd.Period("2020-10")), last, freq="M"):
        if M - 1 not in D.awards.am.values:
            continue
        if M >= first:
            P += [g.assign(auction=M, month=M, mw=_size(g)) for g in _shadow(D, M) + _paid_before(D, M, M) if len(g)]
        for pm in pd.period_range(M + 1, f"{M.year}-12", freq="M"):
            if M.month == 1 or not first <= pm <= last:     # January has no earlier auction for the year's months
                continue
            for g in _paid_before(D, M, pm):
                if not len(g):
                    continue
                # at most FWD x CAP MW per path and month over all auctions; earlier fills are known from posted prices
                k = [(pm, c, s, t) for c, s, t in zip(g.cls, g.src, g.snk)]
                g = g.assign(auction=M, month=pm, mw=np.minimum((FWD * _size(g)).round(1), [FWD * CAP - held.get(i, 0.) for i in k]).round(1))
                price = D.path(D.price, (M, pm, g.cls.iloc[0]), g.src.values, g.snk.values)
                for i, m, ok in zip(k, g.mw, price <= g.limit.values):
                    if ok and m >= .5: held[i] = held.get(i, 0.) + m
                F.append(g[g.mw >= .5])
    cols = ["auction", "month", "cls", "src", "snk", "rule", "mw", "limit", "ref"]
    f = lambda x: pd.concat(x)[cols].query("mw >= .1").reset_index(drop=True) if x else pd.DataFrame(columns=cols)
    return {"ne_ftr_book": f(P + F), "ne_ftr_forward": f(F)}


def positions(data_dir, start, end, **cut):
    return _orders(Data(data_dir, end, **cut), start, end)


def settle(D, o):
    """fill at the clearing price when it is inside the limit, plus slippage; a price far below the last one
    is lifted to (last price - 200% - $25), since such prices belong to a sliver of capacity"""
    parts = []
    for (a, m, c), g in o.groupby(["auction", "month", "cls"]):
        s, t = g.src.values, g.snk.values
        parts.append(g.assign(price=D.path(D.price, (a, m, c), s, t), pay=D.path(D.month, (m, c), s, t)))
    x = pd.concat(parts); x["pay"] = x.pay.where(x.price.notna())
    x["fill"] = (x.price <= x.limit) & x.price.notna()
    x["lost"] = x.fill & x.pay.isna()                             # node left the model after the auction: price paid, nothing received
    px = np.maximum(x.price, x.ref - 2 * x.ref.abs() - 25); px = px + SLIP_ABS + SLIP_REL * px.abs()
    x["paid"] = px
    hrs = x.apply(lambda r: _hours(r["month"], r["cls"]), axis=1)
    x["gross"] = np.where(x.fill, x.mw * (x.pay.fillna(0) - px), 0.)
    x["cost"] = FEE_BID + np.where(x.fill, FEE_CLEAR, 0.); x["mwh"] = np.where(x.fill, x.mw * hrs, 0.)
    return x


_H = {}
def _hours(m, c):
    if m not in _H:
        d = pd.date_range(m.start_time, m.end_time.normalize()); on = 16 * sum(x.weekday() < 5 and x not in _nerc(x.year) for x in d)
        _H[m] = dict(ONPEAK=on, OFFPEAK=24 * len(d) - on)
    return _H[m][c]


def run(data_dir, start, end, detail=False):
    """months without complete congestion data are left out"""
    D = Data(data_dir, end); out = {}
    months = [m for m in pd.period_range(start, end, freq="M") if m in D.full]
    for n, o in _orders(D, start, end).items():
        x = settle(D, o[o.month.isin(months)])
        r = x.groupby("month")[["gross", "cost", "mwh"]].sum().reindex(months, fill_value=0.); r.index = r.index.to_timestamp()
        out[n] = (r, x) if detail else r
    return out
