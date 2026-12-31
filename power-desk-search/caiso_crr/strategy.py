"""California monthly CRR auction: follow last month's trader awards that keep paying more than they cost.

fetch(start, end, data_dir)      downloads through desk.get (one request every 5.1 s)
positions(data_dir, start, end)  bids for each monthly auction: month, tou, source, sink, mw, limit ($/MW for the month)
run(data_dir, start, end)        {"crr_follow": monthly DataFrame gross, cost, mwh}; index = first day of month
Score with desk.score(df, lags=1, best=1, freq="MS").
"""
import calendar, concurrent.futures as cf, datetime as dt, html, io, os, re, sys, threading, time, zipfile
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import desk

PT = ZoneInfo("America/Los_Angeles")
OASIS = "https://oasis.caiso.com/oasisapi/"
MON = "jan feb mar apr may jun jul aug sep oct nov dec".split()
TOU = ("ON", "OFF")
# frozen settings
N_PAST, FIRST_PAST = 12, 2      # past months q-2 .. q-13, all settled in public prices before the auction
PHI = 0.25                      # assumed shortfall cut on positive constraint value when judging past months
SHRINK_Z = 0.5                  # $/MWh added to the standard deviation
LIM = 0.25                      # pay at most last month's price + 25% (+ 0.075 $/MWh)
NORM, LAM, CAP_W, CAP_X, MEAN_SHRINK = 2000.0, 3e-5, 1000.0, 2.0, 0.3
VOL, MIN_MW = 1e5, 0.1          # dollars of past monthly swing per half-book; smallest bid
CUT_SAFETY = 1.10               # modelled shortfall cut raised by 10% (market monitor totals: 1.08 and 1.03 times the model)
FLAT_CUT = 0.31                 # used where no monthly report is found: average published shortfall / notional 2022-24
BID_FEE, SERVICE = 1.0, 0.01    # $ per bid submitted; $/MWh (published 0.0069 in 2024, 0.0079 in 2025)


# ------------------------------------------------------------------ calendar
def add(q, k):
    i = q // 100 * 12 + q % 100 - 1 + k
    return i // 12 * 100 + i % 12 + 1


def months(start, end):
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    q, out = a.year * 100 + a.month, []
    while dt.date(q // 100, q % 100, calendar.monthrange(q // 100, q % 100)[1]) <= b.date():
        out.append(q); q = add(q, 1)
    return out


def days(q):
    return [dt.date(q // 100, q % 100, k) for k in range(1, calendar.monthrange(q // 100, q % 100)[1] + 1)]


def gmt(d):
    return dt.datetime(d.year, d.month, d.day, tzinfo=PT).astimezone(dt.timezone.utc).strftime("%Y%m%dT%H:%M-0000")


def until(d):
    """midnight after day d; for 31 December 2024 the query stays inside 2024, as the guard asks"""
    e = d + dt.timedelta(1)
    return gmt(e) if e != dt.date(2025, 1, 1) else f"{d:%Y%m%d}T23:59-0000"


def holidays(y):
    nth = lambda m, wd, n: dt.date(y, m, 1) + dt.timedelta((wd - dt.date(y, m, 1).weekday()) % 7 + 7 * (n - 1))
    mem = dt.date(y, 5, 31); mem -= dt.timedelta(mem.weekday())
    h = {mem, nth(9, 0, 1), nth(11, 3, 4)}
    for m, d in ((1, 1), (7, 4), (12, 25)):
        x = dt.date(y, m, d); h.add(x + dt.timedelta(1) if x.weekday() == 6 else x)
    return h


def nhours(d):
    a = dt.datetime(d.year, d.month, d.day, tzinfo=PT); e = d + dt.timedelta(1)
    b = dt.datetime(e.year, e.month, e.day, tzinfo=PT)
    return round((b.timestamp() - a.timestamp()) / 3600)


def onpeak(d, h):
    """hour label 1..23/24/25 -> on-peak (hours ending 7-22 prevailing time, Monday to Saturday, not a holiday)"""
    s = nhours(d) - 24
    return d.weekday() != 6 and d not in holidays(d.year) and 7 + s <= h <= 22 + s


def hours(q, tou):
    n = sum(onpeak(d, h) for d in days(q) for h in range(1, nhours(d) + 1))
    return n if tou == "ON" else sum(nhours(d) for d in days(q)) - n


# ------------------------------------------------------------------ downloads
_l = threading.Lock(); _next = [0.0]


def oasis(u):
    with _l:
        w = _next[0] - time.time()
        if w > 0: time.sleep(w)
        _next[0] = time.time() + 5.1
    r = desk.get(OASIS + u, tries=5)
    z = zipfile.ZipFile(io.BytesIO(r))
    return z, [n for n in z.namelist() if n.lower().endswith("csv")]


def save(x, f):
    x.to_parquet(f + ".part", compression="zstd"); os.replace(f + ".part", f)


def get_mcc(d, D):
    f = f"{D}/mcc/{d:%Y%m%d}.parquet"
    if os.path.exists(f): return
    for v in (1, 12, 3):    # a few days are only served under another version number
        z, n = oasis(f"GroupZip?resultformat=6&version={v}&groupid=DAM_LMP_GRP&startdatetime={gmt(d)}&enddatetime={until(d)}")
        n = [k for k in n if "_MCC_" in k]
        if not n: continue
        x = pd.concat([pd.read_csv(z.open(k), usecols=["OPR_DT", "OPR_HR", "NODE", "MW"], dtype={"OPR_HR": "int16", "MW": "float32"}) for k in n])
        x = x[x.OPR_DT == f"{d:%Y-%m-%d}"].drop_duplicates(["OPR_HR", "NODE"])
        w = x.pivot(index="NODE", columns="OPR_HR", values="MW").astype("float32")
        w.index = w.index.astype(str); w.columns = w.columns.astype(str); save(w, f); return
    print("no day-ahead congestion", d, flush=True)


def get_shadow(q, D):
    a, b = days(q)[0], days(q)[-1]
    for n in ("PRC_NOMOGRAM", "PRC_CNSTR"):
        f = f"{D}/sp/{n}_{q}.parquet"
        if os.path.exists(f): continue
        z, c = oasis(f"SingleZip?resultformat=6&version=1&queryname={n}&market_run_id=DAM&startdatetime={gmt(a)}&enddatetime={until(b)}")
        if not c: print("no", n, q, flush=True); continue
        x = pd.concat([pd.read_csv(z.open(k)) for k in c])
        k = [i for i in x if i.endswith("_ID") and i != "MARKET_RUN_ID"][0]; p = [i for i in ("PRC", "MW", "PRICE", "SHADOW_PRC") if i in x][0]
        save(pd.DataFrame(dict(d=x.OPR_DT.astype(str), h=x.OPR_HR.astype(int), k=x[k].astype(str), v=x[p].astype(float))), f)


def get_auction(q, D, seasonal=True):
    """clearing prices of every auction covering the month, then the awards of each, by the names the first answer gives"""
    a, b = days(q)[0], days(q)[-1]
    t = f"&startdatetime={q}01T08:00-0000&enddatetime={b:%Y%m%d}T07:00-0000"
    f = f"{D}/clr/{q}.parquet"
    if not os.path.exists(f):
        z, c = oasis("SingleZip?resultformat=6&version=1&queryname=CRR_CLEARING&market_name=ALL" + t)
        if not c: print("no auction prices", q, flush=True); return
        save(pd.concat([pd.read_csv(z.open(k), usecols=["MARKET_NAME", "MARKET_TERM", "TIME_OF_USE", "START_DATE", "END_DATE", "APNODE_ID", "APNODE_ID_PRICE"]) for k in c]), f)
    x = pd.read_parquet(f)
    for m, term in x[["MARKET_NAME", "MARKET_TERM"]].drop_duplicates().itertuples(index=False):
        # the answer lists rights in force in the month asked, so seasonal awards are kept by month (needed for settlement only)
        f = f"{D}/inv/{m}.parquet" if term == "Monthly" else f"{D}/inv/{m}_{q}.parquet"
        if os.path.exists(f) or not (term == "Monthly" or (term == "Seasonal" and seasonal)): continue
        z, c = oasis(f"SingleZip?resultformat=6&version=1&queryname=CRR_INVENTORY&market_name={m}" + t)
        if not c: print("no awards", m, flush=True); continue
        save(pd.concat([pd.read_csv(z.open(k), usecols=["TIME_OF_USE", "START_DATE", "END_DATE", "CRR_TYPE", "SOURCE_APNODE_ID", "SINK_APNODE_ID", "MW_AMOUNT", "OWNER_NAME"]) for k in c]), f)


def get_report(q, D):
    f = f"{D}/perf/{q}.html"
    try: desk.get(f"https://www.caiso.com/content/monthly-market-performance/{MON[q % 100 - 1]}-{q // 100}/congestion-revenue-rights.html", f, tries=2)
    except PermissionError: raise
    except Exception as e: print("no monthly report", q, repr(e)[:80], flush=True)


def fetch(start, end, data_dir):
    for k in ("mcc", "sp", "clr", "inv", "perf"): os.makedirs(f"{data_dir}/{k}", exist_ok=True)
    T = months(start, end); M = [add(T[0], -k) for k in range(N_PAST + FIRST_PAST - 1, 0, -1)] + T
    jobs = [(get_auction, q) for q in M] + [(get_shadow, q) for q in M] + [(get_report, q) for q in T] + [(get_mcc, d) for q in M for d in days(q)]
    def one(j):
        try: j[0](j[1], data_dir, *([j[1] in T] if j[0] is get_auction else []))
        except PermissionError: raise
        except Exception as e: print(j[0].__name__, j[1], repr(e)[:150], flush=True)
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(one, jobs))


# ------------------------------------------------------------------ one month of public market data
class Store:
    """reads data_dir; month(q) needs only files of month q, book(q) only files of months before q"""
    def __init__(s, D): s.D, s.m, s.p, s.a = D, {}, {}, {}

    def prices(s, q):
        """monthly auction price by node in the sign of congestion: a path costs P[sink] - P[source] $/MW"""
        if q not in s.p:
            x = pd.read_parquet(f"{s.D}/clr/{q}.parquet"); x = x[x.MARKET_TERM == "Monthly"]
            s.p[q] = {t: -g.drop_duplicates("APNODE_ID").set_index("APNODE_ID").APNODE_ID_PRICE for t, g in x.groupby("TIME_OF_USE")}
        return s.p[q]

    def awards(s, q, term):
        if (q, term) not in s.a:
            x = pd.read_parquet(f"{s.D}/clr/{q}.parquet", columns=["MARKET_NAME", "MARKET_TERM"]); L = []
            for m in x[x.MARKET_TERM == term].MARKET_NAME.unique():
                f = f"{s.D}/inv/{m}_{q}.parquet"
                if not os.path.exists(f): f = f"{s.D}/inv/{m}.parquet"
                if os.path.exists(f): L.append(pd.read_parquet(f))
            if not L: s.a[q, term] = None
            else:
                i = pd.concat(L); mid = f"{q // 100}-{q % 100:02d}-15"; s.a[q, term] = i[(i.START_DATE <= mid) & (i.END_DATE >= mid)]
        return s.a[q, term]

    def month(s, q):
        """realised congestion by node (pay) and its split by constraint: shift factors from regressing node congestion on shadow prices"""
        if q in s.m: return s.m[q]
        P = s.prices(q); nodes = sorted(set(P["ON"].index) | set(P["OFF"].index)); W, lab, miss = [], [], 0
        for d in days(q):
            f = f"{s.D}/mcc/{d:%Y%m%d}.parquet"
            if not os.path.exists(f): miss += 1; continue
            w = pd.read_parquet(f).reindex(nodes); W.append(w.T.values); lab += [(f"{d}", int(h), onpeak(d, int(h))) for h in w.columns]
        if miss: print("warning:", q, "days without congestion data:", miss, flush=True)
        if miss > 3: raise FileNotFoundError(f"{q}: {miss} days missing")
        X = np.concatenate(W); known = ~np.isnan(X).all(0); X = np.nan_to_num(X)
        L = [pd.read_parquet(f) for f in (f"{s.D}/sp/{n}_{q}.parquet" for n in ("PRC_NOMOGRAM", "PRC_CNSTR")) if os.path.exists(f)]
        S = pd.concat(L).groupby(["d", "h", "k"]).v.sum().unstack().fillna(0)
        S = S.reindex(pd.MultiIndex.from_tuples([a[:2] for a in lab])).fillna(0); S = S.loc[:, S.abs().sum() > 0]
        A = S.values; B = np.linalg.solve(A.T @ A + 25.0 * np.eye(A.shape[1]), A.T @ X).astype("f4"); on = np.array([a[2] for a in lab])
        z = dict(ix={n: i for i, n in enumerate(nodes) if known[i]}, n=len(nodes), keys=list(S.columns), B=B)
        for t, k in (("ON", on), ("OFF", ~on)): z["mu" + t] = A[k].sum(0); z["pay" + t] = X[k].sum(0); z["H" + t] = max(int(k.sum()), 1)
        s.m[q] = z
        return z

    # -------------------------------------------------------------- signal
    def past(s, q, w):
        """per path and past month: profit $/MWh = payout - assumed cut - auction price of that month (months x paths)"""
        out = []
        for j in range(FIRST_PAST, FIRST_PAST + N_PAST):
            m = add(q, -j)
            try: z, P = s.month(m), s.prices(m)
            except FileNotFoundError: continue
            r = np.full(len(w), np.nan)
            for t in TOU:
                k = np.where((w.tou == t).values)[0]; a = w.src.values[k]; b = w.snk.values[k]
                c = P[t].reindex(b).values - P[t].reindex(a).values
                ok = np.isfinite(c) & (np.abs(c) < 3e4) & np.array([x in z["ix"] and y in z["ix"] for x, y in zip(a, b)], bool)
                if not ok.any(): continue
                k, c = k[ok], c[ok]; ia = [z["ix"][x] for x in a[ok]]; ib = [z["ix"][x] for x in b[ok]]
                g = z["pay" + t][ib] - z["pay" + t][ia]; v = z["mu" + t][:, None] * (z["B"][:, ib] - z["B"][:, ia])
                pos = np.maximum(v, 0).sum(0) + np.maximum(g - v.sum(0), 0)
                r[k] = (g - PHI * pos) / z["H" + t] - c / hours(m, t)
            out.append(r)
        return np.array(out)

    def book(s, q):
        """bids for the auction of month q, from the awards of month q-1 and settled months q-2 and older"""
        p = add(q, -1); i = s.awards(p, "Monthly"); P = s.prices(p)
        load = set(i[i.CRR_TYPE.str.startswith(("LSE", "LMT"))].OWNER_NAME)     # holders of allocated rights: hedgers
        i = i[(i.CRR_TYPE == "AUC") & ~i.OWNER_NAME.isin(load)]
        w = i.rename(columns=dict(TIME_OF_USE="tou", SOURCE_APNODE_ID="src", SINK_APNODE_ID="snk", MW_AMOUNT="mw")).groupby(["tou", "src", "snk"], as_index=False).mw.sum()
        w["p1"] = np.nan
        for t in TOU:
            k = w.tou == t; c = P[t].reindex(w.snk[k]).values - P[t].reindex(w.src[k]).values; c[np.abs(c) > 3e4] = np.nan; w.loc[k, "p1"] = c / hours(p, t)
        w = w[w.p1.notna()].reset_index(drop=True); X = s.past(q, w)
        if len(X) < 6: return None
        n = np.isfinite(X).sum(0); ok = n >= max(3, len(X) // 2); w, X = w[ok].reset_index(drop=True), X[:, ok]
        z = np.nanmean(X, 0) / (np.nanstd(X, 0) + SHRINK_Z); H = w.tou.map({t: hours(q, t) for t in TOU}).values
        Y = np.nan_to_num(X) * H                                              # dollars per MW, scenarios x paths
        a = np.where(z > 0, w.mw.values, 0.0); a *= NORM / a.sum()            # half 1: awards on paths that paid over the past year
        b = solve(Y, w.mw.values * NORM / w.mw.sum() * CAP_X)                 # half 2: risk-aware mix of all awards
        mw = sum(v * min(3 * VOL / 2e5, VOL / max((Y @ v).std(), 1.0)) for v in (a, b)) / 2
        w["mw"] = np.round(mw, 3); w["limit"] = (w.p1 + LIM * (w.p1.abs() + 0.3)) * H
        return w[w.mw >= MIN_MW][["tou", "src", "snk", "mw", "limit"]].reset_index(drop=True)

    # -------------------------------------------------------------- settlement
    def cuts(s, q):
        """share of positive constraint value lost to the monthly shortfall, from the published ten largest constraints"""
        z = s.month(q); flat = np.full(len(z["keys"]), FLAT_CUT), FLAT_CUT
        try: r, D, A = report(f"{s.D}/perf/{q}.html")
        except Exception as e: print("flat cut", q, repr(e)[:60], flush=True); return flat
        L = [x for x in (s.awards(q, "Monthly"), s.awards(q, "Seasonal")) if x is not None]
        i = pd.concat(L); ow = pd.Categorical(i.OWNER_NAME.astype(str)); pos = np.zeros(len(z["keys"])); gross = 0.0
        for t in TOU:
            k = (i.TIME_OF_USE == t).values; J = np.zeros((len(ow.categories), z["n"]), "f4")
            for col, sg in (("SINK_APNODE_ID", 1), ("SOURCE_APNODE_ID", -1)):
                j = i[col][k].map(z["ix"]); g = j.notna().values; np.add.at(J, (ow.codes[k][g], j[g].astype(int).values), sg * i.MW_AMOUNT.values[k][g])
            pos += np.maximum((J @ z["B"].T) * z["mu" + t], 0).sum(0); gross += float(J.sum(0) @ z["pay" + t])
        T = r["CRR Deficit"]; pos *= max(1.0, r["CRR Notional Value"] / max(gross, 1.0))     # awards file lacks long-term rights
        dn = {norm(k): v / 100 * T for k, v in D.items()}; oth = dn.pop("OTHER", 0.0); py = {norm(k): v / 100 * r["CRR Adjusted Payment"] for k, v in A.items()}
        nk = [norm(k) for k in z["keys"]]; o = float(np.clip(oth / max(sum(v for k, v in zip(nk, pos) if k not in dn), 1.0), 0.02, 1))
        if not dn or T <= 0: return flat
        R = [min(np.clip(dn[k] / max(v, 1.0), 0, 1), dn[k] / (dn[k] + py[k]) if py.get(k, 0) > 0 else 1.0) if k in dn else o for k, v in zip(nk, pos)]
        return np.minimum(np.array(R) * CUT_SAFETY, 1), min(o * CUT_SAFETY, 1)

    def settle(s, q, w):
        """filled where the clearing price is at or under the limit; flows netted by constraint as one holder"""
        z = s.month(q); P = s.prices(q); R, o = s.cuts(q); g = cut = paid = mwh = 0.0; n = 0
        for t in TOU:
            v = w[w.tou == t]; c = P[t].reindex(v.snk).values - P[t].reindex(v.src).values
            ok = np.isfinite(c) & (np.abs(c) < 3e4) & (c <= v.limit.values) & v.src.isin(z["ix"]).values & v.snk.isin(z["ix"]).values
            v, c = v[ok], c[ok]; x = np.zeros(z["n"]); np.add.at(x, v.snk.map(z["ix"]).values.astype(int), v.mw.values); np.add.at(x, v.src.map(z["ix"]).values.astype(int), -v.mw.values)
            p = float(z["pay" + t] @ x); f = z["mu" + t] * (z["B"] @ x); g += p; cut += float((R * np.maximum(f, 0)).sum() + o * max(p - f.sum(), 0))
            paid += float(c @ v.mw.values); mwh += v.mw.sum() * hours(q, t); n += len(v)
        return dict(gross=g - cut - paid, cost=BID_FEE * len(w) + SERVICE * mwh, mwh=mwh, payout=g, cut=cut, paid=paid, bids=len(w), awards=n)


def solve(X, cap, it=600):
    """max MEAN_SHRINK*mean - LAM/2*variance, 0 <= w <= cap, sum w <= CAP_W (accelerated projected gradient)"""
    T, N = X.shape; m = X.mean(0); C = X - m; L = LAM * np.linalg.norm(C, 2) ** 2 / T + 1e-9; w = np.zeros(N); y = w.copy(); a = 1.0
    def proj(v):
        z = np.clip(v, 0, cap)
        if z.sum() <= CAP_W: return z
        lo, hi = 0.0, v.max()
        for _ in range(40):
            k = (lo + hi) / 2
            if np.clip(v - k, 0, cap).sum() > CAP_W: lo = k
            else: hi = k
        return np.clip(v - hi, 0, cap)
    for _ in range(it):
        w1 = proj(y + (MEAN_SHRINK * m - LAM * (C.T @ (C @ y)) / T) / L); b = (1 + np.sqrt(1 + 4 * a * a)) / 2; y = w1 + (a - 1) / b * (w1 - w); w, a = w1, b
    return w


def norm(x): return re.sub(r"[^A-Z0-9]", "", x.upper())


def report(f):
    """CAISO monthly market performance page: totals, deficit share and payment share by constraint"""
    t = open(f, encoding="utf8", errors="ignore").read(); mon = MON[int(os.path.basename(f)[4:6]) - 1].upper()
    t = re.sub(r"<(script|style).*?</\1>", "", t, flags=re.S); t = html.unescape(re.sub(r"<[^>]+>", "|", t)); t = re.sub(r"[\s|]*\|[\s|]*", "|", t)
    def table(title):
        i = [m.start() for m in re.finditer(title + r"\|", t)]; s = t[i[-1]:]; s = s[s.index("Percent|") + 8:]; out = {}; buf = ""
        for c in s.split("|")[:80]:
            c = c.strip()
            if re.fullmatch(r"-?\d{1,3}\.\d\d%?", c) and buf: out[buf] = float(c.strip("%")); buf = ""
            elif c.startswith(("Table", "The ", "Figure")) or len(c) > 120: break
            else: buf += c
        return out
    s = t[t.index("Statistics|"):]; k = 0 if s.split("|")[2].upper().startswith(mon) else 1; r = {}
    for n in ("CRR Notional Value", "CRR Deficit", "CRR Adjusted Payment"):
        r[n] = float(re.sub(r"[^\d.]", "", re.search(re.escape(n) + r"\|([^|]*)\|([^|]*)", s).group(1 + k)))
    return r, table("CRR Deficit by Transmission Element"), table("CRR Payment by Transmission Element")


# ------------------------------------------------------------------ entry points
def positions(data_dir, start, end, store=None):
    s = store or Store(data_dir); L = []
    for q in months(start, end):
        try: w = s.book(q)
        except FileNotFoundError as e: print("no book", q, e, flush=True); continue
        if w is not None: L.append(w.assign(month=pd.Timestamp(q // 100, q % 100, 1)))
    return pd.concat(L, ignore_index=True) if L else pd.DataFrame(columns=["tou", "src", "snk", "mw", "limit", "month"])


def run(data_dir, start, end):
    s = Store(data_dir); b = positions(data_dir, start, end, s); rows = {}
    for q in months(start, end):
        d = pd.Timestamp(q // 100, q % 100, 1); w = b[b.month == d]
        try: rows[d] = s.settle(q, w)
        except FileNotFoundError as e: print("not settled, data missing:", q, e, flush=True)
    return {"crr_follow": pd.DataFrame.from_dict(rows, orient="index")}


if __name__ == "__main__":      # python3 strategy.py data_dir start end [fetch]
    D, a, b = sys.argv[1:4]
    if "fetch" in sys.argv: fetch(a, b, D)
    x = run(D, a, b)["crr_follow"]; print(x.round(0).to_string())
    print(desk.score(x, lags=1, best=1, freq="MS"))
