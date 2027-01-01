"""Daily paper trade of long_memory with the four-hour revision. Rules in rules.md. No order is sent.

python live.py            score finished days, then wait for 09:15 UK and record the next day's auction orders
python live.py --check    compare with the backtest positions in SWARM_OUT (needs the study's inputs)
The download, waiting and order file code is the one of mega/live/live.py, so both paper trades see the same data and keep the same deadline."""
import importlib.util, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = f"{HERE}/../.."
os.environ.setdefault("MEGA_LIVE", f"{HERE}/../data/live")
os.environ.setdefault("SWARM_OUT", f"{os.environ['MEGA_LIVE']}/out")       # the study folder does not exist on a hosted machine
for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "LIGHTGBM_NUM_THREADS"):
    os.environ.setdefault(v, "1")
sys.path[:0] = [f"{ROOT}/mega", f"{HERE}/.."]


def module(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s); sys.modules[name] = m; s.loader.exec_module(m)
    return m


base = module("mega_live", f"{ROOT}/mega/live/live.py")
E = module("long_memory_block_entry", f"{HERE}/../entries/long_memory_block/entry.py")
import glob
import numpy as np, pandas as pd
import combine, fetch
M, S, DAY = base.M, base.S, base.DAY
MW, SRC = 10, os.environ.get("SWARM_LIVE_SRC", f"{HERE}/../inputs_live")
SITE = f"{ROOT}/docs/gb-swarm/data/live.json"
base.HERE, base.SITE = HERE, SITE


def _src():
    """The older years, where the entry expects them."""
    os.makedirs(f"{SRC}/mega", exist_ok=True)
    p = f"{SRC}/mega/table_old.parquet"
    if not os.path.exists(p):
        d = pd.read_parquet(f"{HERE}/../inputs/table_old.parquet"); f = d.select_dtypes("float32").columns
        d[f] = d[f].astype("float64"); d.index = d.index.as_unit("ns"); d.to_parquet(p)
    return SRC


def forecast(H, day):
    return E.auction(H[H.dd <= day], "new", str(day.date()), str(day.date()), None, _src())


def order_book(H, day):
    """Same curve rule as the reference, on this model's forecast."""
    day = pd.Timestamp(day)
    keep, M.stage1 = M.stage1, lambda h, a, b: forecast(h, day)
    try:
        return _order_book(H, day)
    finally:
        M.stage1 = keep


_order_book, base.order_book = base.order_book, order_book


def revisions(H, qa, day):
    """Hourly revision and four-hour revision of one day, and the operator-free reference forecast they are averaged with."""
    day = pd.Timestamp(day); H = H[H.dd <= day]
    X, lev = M.inputs2(H)
    F = [M.ridge(H, X, lev, max(day - 400 * DAY, pd.Timestamp("2022-04-01")), day, d) for d in (365, 730, 1500)]
    B = dict(e2=M.mix(H, F, lev), size=M.size2(H, lev))
    q, a = qa.reindex(H.index).fillna(0.0), str(day.date())
    k = H.index[H.dd == day]
    return E.L.revise(H, "new", q, a, a, B, _src())[k].round(2), E.revise(H, "new", q, a, a, B, _src())[k].round(2)


BOOKS = ("block", "hourly", "auction")


def settle():
    files = sorted(glob.glob(f"{HERE}/orders/*.csv"))
    last = base.now().normalize() - 2 * DAY
    done = [f[-14:-4] for f in files if pd.Timestamp(f[-14:-4]) <= last]
    rows, missed = [], []
    if done:
        first = pd.Timestamp(done[0])
        H = base.inputs(last)
        n = S._load(base.FOLDER, "sip", None).set_index("t").niv
        H["niv0"], H["niv1"] = n.reindex(H.index), n.reindex(H.index + 30 * base.MIN).to_numpy()
        f = fetch.final_half_hours(first - DAY, last).resample("h").agg(["mean", "count"])
        H["sipf"] = f["mean"].where(f["count"] == 2).reindex(H.index).where(H.sip.notna())
        os.makedirs(f"{HERE}/positions", exist_ok=True)
        for d in pd.date_range(first, last):
            name, g = f"{d:%Y-%m-%d}", H[H.dd == d]
            p = f"{HERE}/positions/{name}.csv"
            if name not in done:
                missed.append(name)
                rows += [dict(date=name, book=b, gross=0.0, impact=0.0, cost=0.0, net=0.0, mwh=0.0) for b in BOOKS]
                continue
            if not os.path.exists(p):
                if g[["da", "mid", "sip"]].isna().any(axis=1).sum() > 2:
                    print("outcomes not complete yet", name)
                    break
                qa = base.fills(pd.read_csv(f"{HERE}/orders/{name}.csv", parse_dates=["hour_utc"]), H.da).reindex(g.index).fillna(0.0)
                h1, h4 = revisions(H, qa, d)
                pd.DataFrame({"auction_mw": qa * MW, "hourly_mw": h1 * MW, "block_mw": h4 * MW, "rebuilt_at": str(base.now())[:16]}).round(3).to_csv(p, index_label="hour_utc")
            z = pd.read_csv(p, index_col=0, parse_dates=True).reindex(g.index)
            V = g.copy(); V["mid"] = combine.block_mid(g)
            qa = z.auction_mw / MW
            for b, t, q in (("block", V, z.block_mw / MW), ("hourly", g, z.hourly_mw / MW), ("auction", g, qa)):
                rows.append(dict(date=name, book=b, **M.profit(t, qa, q, MW)[["gross", "impact", "cost", "net", "mwh"]].sum().round(2)))
        pd.DataFrame(rows).to_csv(f"{HERE}/ledger.csv", index=False)
    page(rows, files, missed)


def page(rows, files, missed):
    """Results of this model and, on the same days, of the reference strategy's own paper trade."""
    s = {"updated": str(base.now())[:16], "first": files[0][-14:-4] if files else None, "latest_orders": files[-1][-14:-4] if files else None, "days": len(rows) // 3,
         "missed": missed, "dates": sorted({r["date"] for r in rows}), "books": {}}
    add = lambda x: {"net": round(float(np.sum(x))), "t": round(float(base.desk.nw_t(x)), 2) if len(x) >= 30 and np.std(x) > 0 else None, "daily": [round(float(v)) for v in x]}
    for b in BOOKS:
        s["books"][b] = add(np.array([r["net"] for r in rows if r["book"] == b], float))
    p = f"{ROOT}/mega/live/ledger.csv"
    if os.path.exists(p) and rows:
        r = pd.read_csv(p); r = r[r.book == "both"].set_index("date").net.reindex(s["dates"])
        s["reference_days"] = int(r.notna().sum()); s["books"]["reference"] = add(r.fillna(0.0).to_numpy())
    os.makedirs(os.path.dirname(SITE), exist_ok=True)
    json.dump(s, open(SITE, "w"), separators=(",", ":"))


base.settle = settle


def check():
    O = os.environ["SWARM_OUT"]
    P, Q = pd.read_parquet(f"{O}/long_memory_check.parquet"), pd.read_parquet(f"{O}/long_memory_block_check.parquet")
    H = pd.read_parquet(f"{os.environ['SWARM_SRC']}/mega/table_new.parquet")
    for d in sys.argv[2:] or ("2025-10-26", "2026-12-03"):
        d = pd.Timestamp(d); J = H[H.dd <= d].copy()
        J.loc[J.dd == d, ["da", "mid", "sip", "niv", "windo", "nimp", "gas", "dem"]] = np.nan              # the order book must not need the day itself
        o, n = order_book(J, d); k = H.index[H.dd == d]
        qa = base.fills(o, H.da).reindex(k).fillna(0.0)
        h1, h4 = revisions(H, qa, d)
        x = [(a - b[k]).abs().max() for a, b in ((qa, P.qa), (h1, P.q2), (h4, Q.q2))]
        print(f"{d:%Y-%m-%d} hours {n} largest difference, MW per MW: auction {x[0]:.3f} hourly {x[1]:.3f} block {x[2]:.3f}", flush=True)
        assert max(x) <= .03


if __name__ == "__main__":
    check() if "--check" in sys.argv else base.main()
