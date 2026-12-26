"""New England FTR rules on older years: loads archive files (before October 2019) into the frozen strategy's Data class.

Frozen code: ../../newengland/strategy.py, imported and not edited. Everything changed for the older files is in this module (see PLAN.md).
"""
import calendar, csv, glob, io, os, re, sys, warnings
import numpy as np, pandas as pd
R = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(R, "..", "..", "newengland"), os.path.join(R, "..", "..", "common")]
import strategy as S, desk
W = "/home/user/desk/phase2/auctions_old/ne"          # archive auction files, older daily congestion (duplicate rows dropped), monthly congestion report
NEW = "/home/user/desk/newengland/data"               # first-phase files (October 2019 to December 2026), read only
MON = S.MON


def _stem_month(f):
    k = re.search(r"_([a-z]{3})(\d{2,4})", os.path.basename(f))
    if not k or k[1].upper() not in MON: return None
    return pd.Period(f"{int(k[2]) % 100 + 2000}-{MON[k[1].upper()]:02d}", "M")


def archive(first="2013-01"):
    """clearing prices and awards of the monthly auctions in the archive, January 2013 to September 2019, frozen column names"""
    P, A = {}, {}
    for f in sorted(glob.glob(f"{W}/arch/ftrcp_*.csv")) + sorted(glob.glob(f"{W}/arch/ftrslt*_*.csv")):
        m = _stem_month(f)
        if m is None or m < pd.Period(first) or "jan_dec" in f: continue
        cp = "ftrcp_" in f
        names = ["t", "a", "b", "v", "auc", "cls", "id", "name", "type", "px"] if cp else ["t", "a", "b", "v", "auc", "cid", "cust", "src", "srcn", "st", "snk", "snkn", "kt", "bs", "cls", "mw", "px"]
        rows = [r[:len(names)] for r in csv.reader(open(f, encoding="latin1")) if r and r[0].strip() == "D" and len(r) >= len(names) - 0]
        x = pd.DataFrame(rows, columns=names)
        lab = pd.PeriodIndex([pd.Period(f"{int(y) % 100 + 2000}-{MON[k]:02d}", "M") for k, y in (re.split("[ -]", s) for s in x.auc.str.upper().unique())], freq="M")
        if len(lab) != 1 or lab[0] != m: print("label differs from file name:", os.path.basename(f), list(map(str, lab))); m = lab[0]
        x["am"] = x["pm"] = m; (P if cp else A).setdefault(m, []).append(x)
    P = {m: v[0] for m, v in P.items()}; A = {m: v[0] for m, v in A.items()}
    cp = pd.concat(P.values()); r = pd.concat(A.values())
    cp["cls"] = cp.cls.str.upper().map({"ON": "ONPEAK", "OFF": "OFFPEAK", "ONPEAK": "ONPEAK", "OFFPEAK": "OFFPEAK"}); r["cls"] = r.cls.str.upper().str.strip()
    r["bs"] = r.bs.str.upper().str.strip(); r["cid"] = r.cid.astype(float).astype(int).astype(str)
    for c in ("src", "snk"): r[c] = r[c].astype(float).astype(int)
    for c in ("mw", "px"): r[c] = r[c].astype(float)
    cp["id"] = cp.id.astype(float).astype(int); cp["px"] = cp.px.astype(float)
    return cp[["am", "pm", "cls", "id", "name", "type", "px"]], r[["am", "pm", "cid", "cust", "src", "srcn", "st", "snk", "snkn", "kt", "bs", "cls", "mw", "px"]]


def prices_from_awards(a):
    """node prices of one auction rebuilt from award prices (award price = sink price - source price), hub or largest group first.
    Only nodes linked to each other by awards are comparable; other groups get no price."""
    out = []
    for c, g in a.groupby("cls"):
        E = {}
        for s, t, p in g[["src", "snk", "px"]].itertuples(index=False):
            E.setdefault(s, []).append((t, p)); E.setdefault(t, []).append((s, -p))
        best, seen = {}, set()
        for r in E:
            if r in seen: continue
            v, q = {r: 0.0}, [r]
            while q:
                n = q.pop()
                for k, p in E[n]:
                    if k not in v: v[k] = v[n] + p; q.append(k)
            seen |= set(v)
            if len(v) > len(best): best = v
        out.append(pd.DataFrame(dict(id=list(best), px=list(best.values()), cls=c)))
    return pd.concat(out)


def monthly_report():
    """month sums per node from the published monthly average congestion ($/MWh, two decimals) times class hours, February 2013 on"""
    L = []
    for f in sorted(glob.glob(f"{W}/cong/*.csv")):
        x = pd.read_csv(f, skiprows=6, header=None, names=["t", "m", "id", "name", "ONPEAK", "OFFPEAK"], dtype=str); x = x[x.t == "D"]
        x["m"] = pd.PeriodIndex(pd.to_datetime(x.m, format="%m/%d/%Y"), freq="M"); L.append(x)
    x = pd.concat(L).drop_duplicates(["m", "id"]); x["id"] = x.id.astype(int)
    y = x.melt(["m", "id"], ["ONPEAK", "OFFPEAK"], "cls", "v"); y["v"] = pd.to_numeric(y.v, errors="coerce")
    h = {(m, c): S._hours(m, c) for m in y.m.unique() for c in S.CLS}
    y["v"] = y.v * [h[k] for k in zip(y.m, y.cls)]
    return y.groupby(["m", "cls", "id"]).v.sum(min_count=1).unstack("id")


class OldData(S.Data):
    """same attributes as the frozen Data: price, awards, daily, full, month; joins archive and first-phase files up to `end`"""
    def __init__(self, end, day_cut=None, auction_cut=None, first="2013-01"):
        end = pd.Timestamp(end); last = pd.Period(auction_cut or end, "M"); cut = min(pd.Timestamp(day_cut or end), end)
        cp, r = archive(first); a0 = r
        have = set(cp.am)
        for m in sorted(set(r.am) - have):
            z = prices_from_awards(r[r.am == m]); cp = pd.concat([cp, z.assign(am=m, pm=m)]); print("prices rebuilt from awards:", m, len(z))
        L, Q = [cp], [r]
        for p in sorted(glob.glob(f"{NEW}/ftr/cp_*.csv")):
            if "201910" <= p[-10:-4] <= last.strftime("%Y%m") and os.path.getsize(p) > 2000: L.append(S._rows(p, ["t", "auc", "cls", "id", "name", "type", "px"]).drop(columns="auc"))
        for p in sorted(glob.glob(f"{NEW}/ftr/res_*.csv")):
            if "201910" <= p[-10:-4] <= last.strftime("%Y%m") and os.path.getsize(p) > 2000: Q.append(S._rows(p, ["t", "auc", "cid", "cust", "src", "srcn", "st", "snk", "snkn", "kt", "bs", "cls", "mw", "px"]).drop(columns="auc"))
        for x in L[1:]: x["id"] = x.id.astype(float).astype(int); x["px"] = x.px.astype(float)
        for x in Q[1:]:
            for c in ("src", "snk"): x[c] = x[c].astype(float).astype(int)
            for c in ("mw", "px"): x[c] = x[c].astype(float)
        cp = pd.concat(L); r = pd.concat(Q); cp, r = cp[cp.am <= last], r[r.am <= last]
        self.names = cp.dropna(subset=["name"]).drop_duplicates("id").set_index("id").name
        self.price = cp.groupby(["am", "pm", "cls", "id"]).px.first().unstack("id")
        self.all_awards = r
        self.awards = r[~r.srcn.str.contains("ROSETON") & ~r.snkn.str.contains("ROSETON")]
        f = [p for p in sorted(glob.glob(f"{W}/fix/mcc/*.parquet")) + [p for p in sorted(glob.glob(f"{NEW}/mcc/*.parquet")) if p[-16:-8] > "20201231"] if p[-16:-8] <= cut.strftime("%Y%m%d")]   # duplicates dropped to 2020
        self.daily, dfull, D = {c: pd.DataFrame(index=pd.DatetimeIndex([])) for c in S.CLS}, set(), None
        if f:
            d = pd.concat([pd.read_parquet(p).assign(d=pd.Timestamp(p[-16:-8])) for p in f])
            self.daily = {c: g.pivot(index="d", columns="id", values="v") for c, g in d.groupby("cls")}
            n = {pd.Period(k, "M"): v for k, v in pd.Series(1, sorted(d.d.unique())).groupby(lambda t: t.strftime("%Y-%m")).sum().items()}
            dfull = {m for m, k in n.items() if k == m.days_in_month}
            d["m"] = d.d.dt.to_period("M"); D = d[d.m.isin(dfull)].groupby(["m", "cls", "id"]).v.sum().unstack("id").astype(float)
        self.rep = monthly_report(); self.dmonth = D
        lastfull = pd.Period(cut, "M") - (0 if cut.normalize() == pd.Period(cut, "M").end_time.normalize() else 1)
        rep = self.rep[[m not in dfull and m <= lastfull for m in self.rep.index.get_level_values(0)]]
        self.month = (rep if D is None else pd.concat([rep, D])).sort_index(); self.full = set(self.month.index.get_level_values(0))


# ---------------------------------------------------------------- one-bet-per-cluster rule without daily prices
_frozen_cluster = S._one_per_cluster
CL_MONTHS, CL_CORR, CL_SCALE = 12, 0.85, 150.0      # chosen on 2021-24: same number of orders as the daily rule


def cluster_monthly(D, M, c, g, score, months=None, corr=None):
    """as S._one_per_cluster, on monthly instead of daily payouts, for months whose 365-day window lacks daily files"""
    if not len(g): return g
    months, corr = months or CL_MONTHS, corr or CL_CORR
    g = g.assign(o=score).sort_values(["o", "src", "snk"], ascending=[False, True, True])
    k = [(M - i, c) for i in range(2, 2 + months) if (M - i, c) in D.month.index]
    W = D.month.loc[k]
    Z = W.reindex(columns=g.snk).fillna(0).values - W.reindex(columns=g.src).fillna(0).values
    Z = np.sign(Z) * np.log1p(np.abs(Z) / CL_SCALE); nrm = np.sqrt((Z ** 2).sum(0)); Z = Z / np.where(nrm > 1e-3, nrm, 1)
    keep = []
    for i in range(len(g)):
        if not keep or (Z[:, i] @ Z[:, keep]).max() <= corr: keep.append(i)
    return g.iloc[keep]


def cluster(D, M, c, g, score):
    cut = (M - 1).to_timestamp() + pd.Timedelta(days=4)
    return (_frozen_cluster if len(D.daily[c]) and D.daily[c].index.min() <= cut - pd.Timedelta(days=364) else cluster_monthly)(D, M, c, g, score)


# ---------------------------------------------------------------- orders and settlement on any years
FUND = {2014: 0.964}          # share of positive payouts paid (monitor's reports 2015-2021); every other year 100%


def orders(D, start, end, begin="2014-03"):
    """the frozen order loop with its start month moved"""
    import inspect
    ns = dict(vars(S)); src = inspect.getsource(S._orders); assert src.count('"2020-10"') == 1
    ns["_one_per_cluster"] = cluster
    for f in (S._shadow, S._paid_before): exec(inspect.getsource(f), ns)
    exec(src.replace('"2020-10"', f'"{begin}"'), ns)
    return ns["_orders"](D, start, end)


def settle(D, o):
    x = S.settle(D, o); k = x.month.map(lambda m: FUND.get(m.year, 1.0)).values
    cut = np.where(x.fill & (x.pay > 0), x.mw * x.pay * (1 - k), 0.0); x["gross"] = x.gross - cut; x["net"] = x.gross - x.cost
    return x


def monthly(x, start, end):
    r = x.groupby("month")[["gross", "cost", "mwh"]].sum().reindex(pd.period_range(start, end, freq="M"), fill_value=0.0); r.index = r.index.to_timestamp(); return r
