"""Transfer test (PLAN.md): the New England and California auction rules, settings unchanged, in SPP and MISO.
The selection code is imported from the two first-phase files; only data loading, later-month products and settlement are written here."""
import importlib.util, os, sys, warnings
import numpy as np, pandas as pd
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(H, "..", "..")
def _imp(n, p):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
NE = _imp("ne", f"{ROOT}/newengland/strategy.py"); CA = _imp("ca", f"{ROOT}/caiso_crr/strategy.py"); desk = NE.desk
RAW = "/home/user/desk/phase2/auctions_new"
ADMIN = 0.02            # $/MWh, assumed
P = lambda s: pd.PeriodIndex(s, freq="M")

_SLOW = NE._one_per_cluster
def _fast(D, M, c, g, score):
    """same greedy choice as the New England function (checked equal), without copying the matrix for each candidate"""
    if not len(g): return g
    g = g.assign(o=score).sort_values(["o", "src", "snk"], ascending=[False, True, True]); cut = (M - 1).to_timestamp() + pd.Timedelta(days=4)
    if (M, c) not in getattr(D, "_w", {}):
        w = D.daily[c].loc[cut - pd.Timedelta(days=364):cut]; D._w = {(M, c): (w.fillna(0).values, pd.Index(w.columns))}
    W, ix = D._w[(M, c)]; get = lambda k: np.where((i := ix.get_indexer(k)) >= 0, W[:, i], 0.)
    n = len(g); keep, K = [], np.zeros((min(n, 6000), W.shape[0])); B = 512
    for b in range(0, n, B):
        h = g.iloc[b:b + B]; Z = get(h.snk) - get(h.src); Z = np.sign(Z) * np.log1p(np.abs(Z) / 5); nrm = np.sqrt((Z ** 2).sum(0)); Z = (Z / np.where(nrm > 1e-3, nrm, 1)).T
        top = (Z @ K[:len(keep)].T).max(1) if keep else np.full(len(h), -9.)      # against all kept before this block
        k0 = len(keep)
        for i in range(len(h)):
            if top[i] > NE.CORR: continue
            if len(keep) > k0 and (K[k0:len(keep)] @ Z[i]).max() > NE.CORR: continue
            if len(keep) == len(K): K = np.vstack([K, np.zeros_like(K)])
            K[len(keep)] = Z[i]; keep.append(b + i)
    return g.iloc[keep]
NE._one_per_cluster = _fast

class Market:
    """am = auction label (month it is held for), pm = first month of the product, n = months in the product"""
    def __init__(s, name, last="2024-12", raw=RAW):
        s.name = name; B = f"{raw}/{name}"; last = pd.Period(last, "M")
        if name == "spp":
            A = pd.read_parquet(f"{B}/awards.parquet"); X = pd.read_parquet(f"{B}/prices.parquet").rename(columns={"n": "k"}); X["px"] = -X.px     # posted with the opposite sign: a path costs price[source] - price[sink]
            for d in (A, X):
                d["am"] = P(d.auc.astype(str)); d["pm"] = P(d.StartDate.dt.to_period("M")); d["n"] = ((d.EndDate.dt.year - d.StartDate.dt.year) * 12 + d.EndDate.dt.month - d.StartDate.dt.month).astype(int)
        else:
            A = pd.read_parquet(f"{B}/awards.parquet"); A = A[A.auc.str.len() < 9] if A.auc.dtype != "category" else A[~A.auc.astype(str).str.startswith("Annual")]
            X = pd.read_parquet(f"{B}/prices.parquet"); X = X[~X.auc.astype(str).str.startswith("Annual")]
            A = A.rename(columns={"MarketParticipant": "mp", "Source": "src", "Sink": "snk", "Type": "bs", "Class": "cls", "MW": "mw", "ClearingPrice": "px"}); X = X.rename(columns={"SourceSink": "node", "Class": "cls", "ShadowPrice": "px"})
            X["px"] = -X.px             # same sign convention in MISO
            for d in (A, X):
                a = d.auc.astype(str); d["am"] = P(pd.to_datetime(a.str[:5], format="%b%y").dt.to_period("M")); d["pm"] = P(d.StartDate.dt.to_period("M"))
                d["n"] = ((d.EndDate.dt.year - d.StartDate.dt.year) * 12 + d.EndDate.dt.month - d.StartDate.dt.month + 1).astype(int); d["rnd"] = 1
                d["cls"] = d.cls.astype(str).map({"Peak": "ON", "Off-peak": "OFF"})
        s.A, s.X = A[A.am <= last], X[X.am <= last]
    def load(s, day_cut="2024-12-31", raw=RAW):
        B = f"{raw}/{s.name}"; cut = pd.Timestamp(day_cut)
        if s.name == "spp":
            import glob
            d = pd.concat([pd.read_parquet(f, columns=["d", "cls", "n", "sum"]) for f in sorted(glob.glob(f"{B}/mcc/*.parquet"))]); d["n"] = d.n.astype("category"); d["cls"] = d.cls.astype("category"); d = d[d.d <= cut]
            s.daily = {c: g.pivot(index="d", columns="n", values="sum").astype("float32") for c, g in d.groupby("cls", observed=True)}
            f = pd.read_parquet(f"{B}/fund.parquet")["TCR Funding Percentage"].clip(0, 1); s.fund = f[~f.index.duplicated()]
        else:
            d = pd.read_parquet(f"{B}/mcc.parquet", columns=["d", "n", "on", "off"]); d = d[(d.d <= cut) & (d.d >= "2021-12-01")]
            s.daily = {c: d.pivot(index="d", columns="n", values=v).astype("float32") for c, v in (("ON", "on"), ("OFF", "off"))}
            s.fund = None
        idx = s.daily["OFF"].index; s.daily = {c: w.reindex(idx) for c, w in s.daily.items()}
        on = s.daily["ON"]; s.wk = on.notna().any(axis=1).values if s.name == "spp" else (on.abs().sum(axis=1) > 0).values
        cnt = pd.Series(1, idx).groupby(idx.to_period("M")).sum(); s.full = {m for m, k in cnt.items() if k == m.days_in_month}
        s.month = pd.concat({c: w.groupby(idx.to_period("M")).sum(min_count=1).astype(float) for c, w in s.daily.items()}).swaplevel().sort_index()
        s.month = s.month[[m in s.full for m in s.month.index.get_level_values(0)]]
        s.hrs = {}
        for m in s.full:
            k = pd.date_range(m.start_time, m.end_time.normalize()); nh = NE._nerc(m.year); on = 16 * sum(x.weekday() < 5 and x not in nh for x in k); s.hrs[m] = dict(ON=on, OFF=24 * len(k) - on)
        return s
    def pay(s, m, c, a, b, fund=True):
        """$/MW of one month for paths a -> b, positive days cut by the funding share"""
        w = s.daily[c]; k = (w.index >= m.start_time) & (w.index <= m.end_time); w = w[k]
        z = w.reindex(columns=b).values - w.reindex(columns=a).values
        z = np.where(np.isnan(z).all(0), np.nan, np.nan_to_num(z))
        if not fund: return z.sum(0)
        if s.name == "spp":
            f = s.fund.reindex(w.index).fillna(s.fund.mean()).values[:, None]; return np.where(z > 0, z * f, z).sum(0)
        g = z.sum(0); return np.where(g > 0, .95 * g, g)

# ------------------------------------------------------------------ New England rules
def ne_data(mk):
    """object with the fields the New England code expects; prices keyed by last round"""
    D = NE.Data.__new__(NE.Data); X = mk.X.sort_values("rnd"); node = "k" if mk.name == "spp" else "node"
    one = X[(X.n == 1)] if mk.name != "spp" else X[X.n == 1]
    D.price = one.assign(cls=one.cls.astype(str)).groupby(["am", "pm", "cls", node], observed=True).px.last().unstack(node)
    D.long = X.assign(cls=X.cls.astype(str)).groupby(["am", "pm", "n", "cls", node], observed=True).px.last().unstack(node)
    a = mk.A[mk.A.n == 1]; D.awards = pd.DataFrame(dict(am=a.am, pm=a.pm, cid=a.mp.astype(str), src=a.src.astype(str), snk=a.snk.astype(str), bs=a.bs.astype(str), cls=a.cls.astype(str), mw=a.mw, px=a.px))
    D.daily = {c: w.rename(columns=str) for c, w in mk.daily.items()}; D.full = mk.full; D.month = mk.month.rename(columns=str)
    D.price.columns = D.price.columns.astype(str); D.long.columns = D.long.columns.astype(str)
    return D

def ne_orders(mk, D, first, last):
    first, last = pd.Period(first, "M"), pd.Period(last, "M"); O, held = [], {}; am = set(D.awards.am.unique()); L = D.long.index.droplevel("cls").unique()
    for M in pd.period_range(first - 11, last, freq="M"):
        if M - 1 not in am or M not in am: continue
        if M >= first:
            O += [g.assign(auction=M, month=M, n=1, mw=NE._size(g)) for g in NE._shadow(D, M) + NE._paid_before(D, M, M) if len(g)]
        for (a, pm, n) in [k for k in L if k[0] == M and k[1] > M]:
            if not first <= pm or pm + (n - 1) > last: continue
            for c in ("OFF", "ON"):
                w = D.awards; w = w[(w.am == w.pm) & (w.am >= M - 6) & (w.am <= M - 1) & (w.bs == "BUY") & (w.cls == c)]
                g = w[["src", "snk", "cls"]].drop_duplicates(); g = NE._history(D, M, c, g); s_, t_ = g.src.values, g.snk.values
                g["last"] = D.path(D.price, (M - 1, M - 1, c), s_, t_) * n if mk.name == "spp" else D.path(D.long, (M - 1, pm, n, c), s_, t_)     # change 3 and 4
                g = g[(g.m12 > 10) & (g.neg <= .25) & g["last"].notna()]
                if not len(g): continue
                g = NE._one_per_cluster(D, M, c, g, ((g.m12 - g["last"] / n) / (g.sd + 20)).clip(-3, 3))
                g = g.assign(limit=.75 * g.m12 * n, ref=g["last"], rule="forward")
                k = [(pm, n, c, i, j) for i, j in zip(g.src, g.snk)]; size = (NE.RISK / np.maximum(g.sd, .5 * g.ref.abs() / n)).clip(upper=NE.CAP).round(1)
                g = g.assign(auction=M, month=pm, n=n, mw=np.minimum((NE.FWD * size).round(1), [NE.FWD * NE.CAP - held.get(i, 0.) for i in k]).round(1))
                price = D.path(D.long, (M, pm, n, c), g.src.values, g.snk.values)
                for i, m, ok in zip(k, g.mw, price <= g.limit.values):
                    if ok and m >= .5: held[i] = held.get(i, 0.) + m
                O.append(g[g.mw >= .5])
    cols = ["auction", "month", "n", "cls", "src", "snk", "rule", "mw", "limit", "ref"]
    return pd.concat(O)[cols].query("mw >= .1").reset_index(drop=True)

def settle(mk, long, o, floor=True, impact=True, fees=(NE.FEE_BID, NE.FEE_CLEAR)):
    """one row per order and delivery month; product cost spread equally over its months"""
    R = []
    for (a, m, n, c), g in o.groupby(["auction", "month", "n", "cls"]):
        s, t = g.src.values, g.snk.values; px = NE.Data.path(long, (a, m, n, c), s, t); ok = np.isfinite(px) & (px <= g.limit.values)
        p = np.maximum(px, g.ref.values - 2 * np.abs(g.ref.values) - 25) if floor else px
        if impact: p = p + n * NE.SLIP_ABS + NE.SLIP_REL * np.abs(p)
        for j in range(n):
            q = m + j; y = mk.pay(q, c, s, t); y = np.where(ok, np.nan_to_num(y), 0.)
            h = mk.hrs[q][c]; mw = np.where(ok, g.mw.values, 0.)
            R.append(g.assign(dm=q, price=px / n, paid=p / n, pay=y, fill=ok, gross=np.where(ok, mw * (y - p / n), 0.), mwh=mw * h, cost=(fees[0] + np.where(ok, fees[1], 0.)) / n + ADMIN * mw * h))
    return pd.concat(R)

def monthly(x, first, last):
    r = x.groupby("dm")[["gross", "cost", "mwh"]].sum().reindex(pd.period_range(first, last, freq="M"), fill_value=0.); r.index = r.index.to_timestamp(); return r

# ------------------------------------------------------------------ California rule
def loads(mk, raw=RAW):
    d = pd.read_csv(f"{raw}/{mk.name}/load.csv"); d["l"] = d.share.ge(.5) | (d["named"] if "named" in d else False)
    return {y: set(g.mp[g.l].astype(str)) for y, g in d.groupby("y")}

def ca_book(mk, D, q, L, only=None, limit=CA.LIM):
    """California `Store.book`, with the funding share in place of the 25% cut (change 8)"""
    y = max(min(L), min(max(L), q.year if q.month >= 7 else q.year - 1)); a = D.awards
    a = a[(a.am == q - 1) & (a.pm == q - 1) & (a.bs == "BUY") & ~a.cid.isin(L[y])]
    if only is not None: a = a[a.cid.isin(only)]
    w = a.rename(columns=dict(cls="tou")).groupby(["tou", "src", "snk"], as_index=False).mw.sum(); w["p1"] = np.nan
    for t in ("ON", "OFF"):
        k = (w.tou == t).values; w.loc[k, "p1"] = D.path(D.price, (q - 1, q - 1, t), w.src[k].values, w.snk[k].values) / mk.hrs[q - 1][t]
    w = w[w.p1.notna()].reset_index(drop=True); X = []
    for j in range(CA.FIRST_PAST, CA.FIRST_PAST + CA.N_PAST):
        m = q - j; r = np.full(len(w), np.nan)
        if m not in mk.full or (m, m, "ON") not in D.price.index: continue
        phi = 1 - float(mk.fund.reindex(pd.date_range(m.start_time, m.end_time.normalize())).mean()) if mk.fund is not None else .05
        for t in ("ON", "OFF"):
            k = (w.tou == t).values; s_, t_ = w.src[k].values, w.snk[k].values; g = D.path(D.month, (m, t), s_, t_); c = D.path(D.price, (m, m, t), s_, t_)
            r[k] = (g - np.nan_to_num(phi, nan=.1) * np.maximum(g, 0) - c) / mk.hrs[m][t]
        X.append(r)
    if len(X) < 6: return None
    X = np.array(X); n = np.isfinite(X).sum(0); ok = n >= max(3, len(X) // 2); w, X = w[ok].reset_index(drop=True), X[:, ok]
    z = np.nanmean(X, 0) / (np.nanstd(X, 0) + CA.SHRINK_Z); Hh = w.tou.map(mk.hrs[q]).values; Y = np.nan_to_num(X) * Hh
    a = np.where(z > 0, w.mw.values, 0.); a = a * CA.NORM / a.sum(); b = CA.solve(Y, w.mw.values * CA.NORM / w.mw.sum() * CA.CAP_X)
    w["mw"] = np.round(sum(v * min(3 * CA.VOL / 2e5, CA.VOL / max((Y @ v).std(), 1.)) for v in (a, b)) / 2, 3)
    w["limit"] = (w.p1 + limit * (w.p1.abs() + .3)) * Hh; w["ref"] = w.p1 * Hh
    return w[w.mw >= CA.MIN_MW].rename(columns=dict(tou="cls")).assign(auction=q, month=q, n=1, rule="ca")[["auction", "month", "n", "cls", "src", "snk", "rule", "mw", "limit", "ref"]]

def ca_orders(mk, D, first, last):
    L = loads(mk); O = [ca_book(mk, D, q, L) for q in pd.period_range(first, last, freq="M")]; return pd.concat([o for o in O if o is not None], ignore_index=True)

SPAN = dict(spp=("2015-06", "2024-12"), miso=("2023-02", "2024-12"))
def main(name):
    mk = Market(name).load(); D = ne_data(mk); f, l = SPAN[name]; out = f"{RAW}/{name}/transfer"; os.makedirs(out, exist_ok=True); S = {}
    o = ne_orders(mk, D, f, l); x = settle(mk, D.long, o); x.to_parquet(f"{out}/ne.parquet"); S["ne_book"] = monthly(x, f, l); S["ne_forward"] = monthly(x[x.rule == "forward"], f, l)
    o = ca_orders(mk, D, f, l); fees = (CA.BID_FEE, 0.); x = settle(mk, D.long, o, floor=False, fees=fees); x.to_parquet(f"{out}/ca.parquet"); f2 = str(o.auction.min()); S["ca_follow"] = monthly(x, f2, l)
    x = settle(mk, D.long, o, floor=False, impact=False, fees=fees); x.to_parquet(f"{out}/ca_noimpact.parquet"); S["ca_follow_noimpact"] = monthly(x, f2, l)
    for k, v in S.items():
        v.to_csv(f"{out}/{k}.csv", index_label="month"); r = desk.score(v, lags=1, best=1, freq="MS"); print(name, k, {a: (round(b, 2) if isinstance(b, float) else b) for a, b in r.items()}, flush=True)

if __name__ == "__main__": main(sys.argv[1])
