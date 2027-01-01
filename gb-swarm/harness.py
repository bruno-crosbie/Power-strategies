"""Shared test bench of the ten-model comparison. Rules in RULES.md.

  python harness.py base                       build the reference strategy for the folder in SWARM_SRC
  python harness.py score NAME ["note"]        score entries/NAME/entry.py on the design years; every run is written to trials/NAME.csv
  python harness.py leak NAME                  scramble later data and check that no decision moves

SWARM_SRC  folder of inputs (design = cut at 31 Dec 2024)      SWARM_OUT  folder for caches and position files
"""
import csv, fcntl, hashlib, importlib.util, os, pickle, sys, time
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "LIGHTGBM_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f"{HERE}/../mega")
import numpy as np, pandas as pd
import auction as S, desk, model as M

SRC = os.environ.get("SWARM_SRC", "/home/user/swarm/design")
OUT = os.environ.get("SWARM_OUT", "/home/user/swarm/out")
os.makedirs(OUT, exist_ok=True)
MW, FULL = 10, 5
# period -> table, first day positions are needed, first and last scored day
PERIODS = {"design": ("new", "2022-09-01", "2022-10-01", "2024-12-31"), "older": ("old", "2017-10-01", "2017-10-01", "2020-09-30"),
           "check": ("new", "2022-09-01", "2025-01-01", "2026-12-23"),
           "second": ("old", "2020-10-01", "2020-10-01", "2021-06-23")}            # needs the longer older table of second.py
OUTCOMES = ["sip", "mid", "niv", "nimp", "gas", "windo", "dem"]


def table(k):
    return pd.read_parquet(f"{SRC}/mega/table_{k}.parquet")


def base(k, H=None):
    """The present combined strategy, for entries that build on it: D (auction forecast on the price grid), qa, q2, e2, gain, lev, size."""
    p = f"{OUT}/base_{k}.pkl"
    if H is None and os.path.exists(p):
        return pickle.load(open(p, "rb"))
    full = H is None
    H = table(k) if full else H
    a = "2022-09-01" if k == "new" else "2017-10-01"
    end = min(H.dd.max(), pd.Timestamp("2026-12-23"))
    D = M.stage1(H, a, end)
    qa, gain = M.curve(D, H)
    X, lev = M.inputs2(H)
    E = [M.ridge(H, X, lev, "2022-04-01" if k == "new" else a, end, d) for d in (365, 730, 1500)]
    e2, size = M.mix(H, E, lev), M.size2(H, lev)
    B = dict(D=D, qa=qa, gain=gain, e2=e2, lev=lev, size=size, q2=M.join(qa, e2, FULL, size))
    if full:
        pickle.dump(B, open(p, "wb"))
    return B


def orders(ix, aux, qb, qs):
    """Volumes wanted at each price step p7 + GRID * lev, MW per MW of limit. Buying falls with price and selling rises with it (enforced here)."""
    return dict(ix=ix, aux=aux, qb=np.clip(np.minimum.accumulate(qb, axis=1), 0, 1), qs=np.clip(np.minimum.accumulate(qs[:, ::-1], axis=1)[:, ::-1], 0, 1))


def fill(O, H):
    """MW filled at the auction price that cleared."""
    if "P" in O:
        return M.curve(O, H)[0]
    at, G = O["aux"], M.G
    g = ((H.da.reindex(O["ix"]) - at.p7) / at.lev).to_numpy()
    n, ok = np.arange(len(g)), np.isfinite(g)
    up, dn = np.searchsorted(G, g - 1e-9), np.searchsorted(G, g + 1e-9, side="right") - 1
    b = np.where((up < len(G)) & ok, O["qb"][n, np.clip(up, 0, len(G) - 1)], 0)
    s = np.where((dn >= 0) & ok, O["qs"][n, np.clip(dn, 0, len(G) - 1)], 0)
    return pd.Series(np.round(b - s, 2), O["ix"]).reindex(H.index).fillna(0.0)


def load(name):
    d = f"{HERE}/entries/{name}"
    sys.path.insert(0, d)
    s = importlib.util.spec_from_file_location(f"entry_{name}", f"{d}/entry.py")
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m


def positions(m, H, k, start, end, B):
    """B comes from the same table and may be longer than H."""
    B = {x: (v.reindex(H.index) if isinstance(v, pd.Series) else v) for x, v in B.items()}
    O = m.auction(H, k, start, end, B, SRC) if hasattr(m, "auction") else None
    qa = B["qa"] if O is None else fill(O, H)
    q2 = m.revise(H, k, qa, start, end, B, SRC) if hasattr(m, "revise") else M.join(qa, B["e2"], FULL, B["size"])
    return qa.clip(-1, 1).fillna(0).round(2), q2.reindex(H.index).fillna(0).clip(-1, 1).round(2)


def report(H, qa, q2, a, b, ref=None):
    o = M.profit(H, qa, q2, MW)
    r = M.score(o, a, b)
    w = H.copy(); w["mid"] = H.mid + np.sign(q2 - qa)
    r["fill1worse"] = M.score(M.profit(w, qa, q2, MW), a, b)["net"]
    if ref is not None:
        x, y = M.daily(o, a, b).net, M.daily(M.profit(H, *ref, MW), a, b).net
        half = M.profit(H, (qa + ref[0]) / 2, (q2 + ref[1]) / 2, MW)
        r.update(gain=round((x - y).sum()), t_gain=round(float(desk.nw_t(x - y)), 2), corr=round(float(x.corr(y)), 2), mixed_sharpe=M.score(half, a, b)["sharpe"])
    return r


KEYS = ["net", "per_mwh", "t", "sharpe", "drawdown", "double_cost", "fill1worse", "no_best5", "half1", "half2", "gain", "t_gain", "corr", "mixed_sharpe", "mwh", "by_year"]


def score(name, note="", which=("design", "older"), log=True):
    m, res = load(name), {}
    for w in which:
        k, s, a, b = PERIODS[w]
        if k not in getattr(m, "TABLES", ("new", "old")):
            continue
        H, B = table(k), base(k)
        end = min(pd.Timestamp(b), H.dd.max())
        H = H[H.dd <= end]
        qa, q2 = positions(m, H, k, s, str(end.date()), B)
        r = res[w] = report(H, qa, q2, a, b, (B["qa"].reindex(H.index), B["q2"].reindex(H.index)))
        pd.DataFrame({"qa": qa, "q2": q2}).to_parquet(f"{OUT}/{name}_{w}.parquet")
        print(f"{name} {w}:", {x: r[x] for x in KEYS}, flush=True)
        if log:
            os.makedirs(f"{HERE}/trials", exist_ok=True)
            p = f"{HERE}/trials/{name}.csv"; new = not os.path.exists(p)
            with open(p, "a", newline="") as f:
                c = csv.writer(f)
                if new: c.writerow(["time", "code", "note", "period"] + KEYS)
                code = hashlib.sha1(open(f"{HERE}/entries/{name}/entry.py", "rb").read()).hexdigest()[:8]
                c.writerow([time.strftime("%H:%M"), code, note, w] + [r[x] for x in KEYS])
    return res


def leak(name):
    """Everything after the decision is scrambled. The auction orders of a day and the revision of single hours must not move."""
    m = load(name)
    k = getattr(m, "TABLES", ("new",))[0]
    rng = np.random.default_rng(0)
    for day in ("2023-03-26", "2024-01-17") if k == "new" else ("2018-03-25", "2019-11-13"):
        d = pd.Timestamp(day); a = str(d.replace(day=1).date())
        H = table(k); H = H[H.dd <= d + pd.Timedelta(days=1)]
        loc = lambda t: pd.Timestamp(t).tz_localize(S.UK).tz_convert("UTC").tz_localize(None)
        cutA = loc(d - pd.Timedelta(days=1) + pd.Timedelta(hours=9, minutes=15))
        full = base(k)

        def cutbase(J):                                          # reference forecasts are remade on the scrambled table
            D = M.stage1(J, a, d); qa, gain = M.curve(D, J); X, lev = M.inputs2(J)
            E = [M.ridge(J, X, lev, d.replace(day=1) - pd.DateOffset(months=4), d, n) for n in (365, 730, 1500)]
            e2, size = M.mix(J, E, lev), M.size2(J, lev)
            return dict(D=D, qa=qa, gain=gain, e2=e2, lev=lev, size=size, q2=M.join(qa, e2, FULL, size))

        def scr(J, late, da):
            J = J.copy()
            for x in OUTCOMES:
                J.loc[late, x] = rng.permutation(J.loc[late, x].to_numpy()) * 1.3 + 11
            for x in ("niv0", "niv1", "sipf"):
                J.loc[late, x] = J.loc[late, x] * -1.7 + 5
            J.loc[da, "da"] = rng.permutation(J.loc[da, "da"].to_numpy()) * 1.3 + 7
            return J
        B0 = cutbase(H)
        if hasattr(m, "auction"):
            J = scr(H, H.index >= cutA - pd.Timedelta(minutes=75), H.dd >= d)
            u, v = (m.auction(h, k, a, day, b, SRC) for h, b in ((H, B0), (J, cutbase(J))))
            i = [list(x["ix"]).index(H.index[H.dd == d][0]) for x in (u, v)]
            for c in ("P", "qb", "qs"):
                if c in u:
                    assert np.nanmax(np.abs(u[c][i[0]:] - v[c][i[1]:])) < 2e-3, f"{day}: auction orders use later data ({c})"
        if hasattr(m, "revise"):
            qa = fill(m.auction(H, k, a, day, B0, SRC), H) if hasattr(m, "auction") else B0["qa"]
            q0 = m.revise(H, k, qa, a, day, B0, SRC)
            for h in (2, 13, 20):
                t = H.index[H.dd == d][h]
                J = scr(H, H.index >= t - pd.Timedelta(minutes=510 + 75), H.dd > d)
                q1 = m.revise(J, k, qa, a, day, cutbase(J), SRC)
                assert abs(q0[t] - q1[t]) < 1.1e-2, f"{day} hour {h}: revision uses later data ({q0[t]} {q1[t]})"
        print(day, "no later value used", flush=True)


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "base":
        for k in ("new", "old"):
            base(k)
            w = "design" if k == "new" else "older"
            H, B = table(k), base(k)
            print(w, {x: y for x, y in report(H, B["qa"], B["q2"], *PERIODS[w][2:]).items() if x in KEYS}, flush=True)
    elif c == "score":
        score(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")
    elif c == "leak":
        leak(sys.argv[2])
