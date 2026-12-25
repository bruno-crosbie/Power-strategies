"""Five European energy ideas, scored to the rules in RULES.md.

python study.py dev      score every version on the development period, save the chosen ones
python study.py unseen   score the chosen versions once on the unseen period
Data folder: EUROPE_DATA (not in the repo, see README.md).
"""
import glob, json, os, sys
import numpy as np
import pandas as pd

DATA = os.environ.get("EUROPE_DATA", "/mnt/project-files/europe/data")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
CET = "Europe/Paris"
COST_IMB, COST_GAS = 3.0, 0.05
SPLIT = pd.Timestamp("2025-01-01", tz=CET)
START = pd.Timestamp("2021-01-01", tz=CET)


def tstat(x, lags=5):
    x = np.asarray(x, float); n = len(x)
    if n < 20: return float("nan")
    e = x - x.mean(); v = e @ e / n
    for k in range(1, lags + 1):
        v += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / np.sqrt(v / n))


# ---------- loaders ----------
def zone_prices():
    p = pd.read_csv(f"{DATA}/europe_prices.csv", index_col=0)
    p.index = pd.to_datetime(p.index, utc=True)
    return p


def quarter_da(zone, mapcode, p):
    """Day-ahead price per quarter hour: hourly auction to Sep 2025, quarter-hourly after."""
    idx = pd.date_range("2020-12-25", "2025-12-31 23:45", freq="15min", tz="UTC")
    s = p[zone].reindex(idx.floor("h")); s.index = idx
    new = []
    for f in sorted(glob.glob(f"{DATA}/entsoe/2025_1*.csv")):
        d = pd.read_csv(f, sep="\t")
        d = d[(d.MapCode == mapcode) & (d.ResolutionCode == "PT15M") & (d.ContractType == "Day-ahead")]
        new.append(d.set_index(pd.to_datetime(d["DateTime(UTC)"], utc=True))["Price[Currency/MWh]"])
    q = pd.concat(new); q = q[~q.index.duplicated()]
    s.update(q)
    return s


def localise(t):
    return pd.DatetimeIndex(t).tz_localize(CET, ambiguous="NaT", nonexistent="NaT")


def nl_imbalance():
    out = []
    for f in sorted(glob.glob(f"{DATA}/tennet/*.csv")):
        d = pd.read_csv(f, sep=None, engine="python")
        out.append(pd.DataFrame({"long": d["Price Surplus"].values, "short": d["Price Shortage"].values},
                                index=localise(pd.to_datetime(d["Timeinterval Start Loc"]))))
    d = pd.concat(out); d = d[d.index.notna()]
    return d[~d.index.duplicated()].tz_convert("UTC").astype(float)


def fr_imbalance():
    out = []
    for f in sorted(glob.glob(f"{DATA}/fr_imb/*.csv")):
        d = pd.read_csv(f, sep=";", skiprows=1, header=0, encoding="utf-8-sig", na_values=["N/A"])
        d = d[d.iloc[:, 0].astype(str).str.match(r"\d\d/\d\d/\d{4} \d\d:\d\d")]
        t0, t1 = (pd.to_datetime(d.iloc[:, k], format="%d/%m/%Y %H:%M") for k in (0, 1))
        x = pd.DataFrame({"long": pd.to_numeric(d.iloc[:, 4]).values, "short": pd.to_numeric(d.iloc[:, 5]).values},
                         index=localise(t0))
        half = ((t1 - t0).dt.total_seconds() == 1800).values
        y = x[half].copy(); y.index = y.index + pd.Timedelta("15min")
        out += [x, y]
    d = pd.concat(out); d = d[d.index.notna()]
    return d[~d.index.duplicated()].sort_index().tz_convert("UTC")


def gas():
    d = pd.read_excel(f"{DATA}/Clean_ttf_dataset.xlsx")[["Date", "TTF"]].dropna()
    return d.set_index("Date")["TTF"].sort_index()


# ---------- ideas: each version returns a position per period (+1 long, -1 short) ----------
def daily(pos, da, imb, cost=COST_IMB):
    """EUR per day for 1 MW, by local delivery day, on days with a trade."""
    d = pd.DataFrame({"p": pos, "da": da}).join(imb, how="inner").dropna()
    d = d[d.p != 0]
    pnl = np.where(d.p > 0, d["long"] - d.da, d.da - d["short"]) - cost
    h = pd.Series(pnl * 0.25, index=d.index.tz_convert(CET))
    return h.groupby(h.index.normalize()).agg(["sum", "size"]).rename(columns={"sum": "pnl", "size": "n"})


def build():
    p = zone_prices()
    nl, fr = quarter_da("NL", "NL", p), quarter_da("FR", "FR", p)
    inl, ifr = nl_imbalance(), fr_imbalance()
    V = {}
    for L in (10, 0, -10, -30):
        V[f"1|limit {L}"] = lambda c, L=L: daily((nl <= L).astype(float), nl, inl, c)
    ch = p["CH"].reindex(nl.index.floor("h")); ch.index = nl.index
    gap = fr - ch
    for X in (5, 10, 20, 40):
        for side in ("buy", "sell", "both"):
            pos = (gap <= -X).astype(float) * (side != "sell") - (gap >= X).astype(float) * (side != "buy")
            V[f"2|X {X} {side}"] = lambda c, pos=pos: daily(pos, fr, ifr, c)
    # 4 tired reactors
    n = pd.read_csv(f"{DATA}/fr_nuclear.csv", encoding="utf-8-sig")
    n = pd.Series(n.nucleaire.values, index=pd.to_datetime(n.date_heure, utc=True).dt.tz_convert(CET)).dropna().sort_index()
    h, day = n.index.hour, n.index.tz_localize(None).normalize()
    am, pm = (h >= 5) & (h < 10), (h >= 11) & (h < 17)
    dip = n[am].groupby(day[am]).max() - n[pm].groupby(day[pm]).min()
    dip = dip.asfreq("D")
    loc = fr.index.tz_convert(CET); lday = loc.tz_localize(None).normalize()
    for Q in (0.70, 0.85, 0.95):
        on = (dip > dip.shift(1).rolling(365, min_periods=250).quantile(Q)).astype(float).shift(2)
        for a, b in ((18, 21), (19, 23)):
            pos = pd.Series(np.where((loc.hour >= a) & (loc.hour < b), on.reindex(lday).fillna(0).values, 0), fr.index)
            V[f"4|quantile {Q} {a}-{b}h"] = lambda c, pos=pos: daily(pos, fr, ifr, c)
    # 5 cornered grid: hourly gap by local day and hour, lagged one day
    g = (p.NL - p.DE_LU).tz_convert(CET)
    g = g.groupby([g.index.tz_localize(None).normalize(), g.index.hour]).mean().unstack().asfreq("D")
    for K in (1, 3):
        s = g.rolling(K).mean().shift(1).stack()
        s = s.reindex(pd.MultiIndex.from_arrays([lday, loc.hour])).values
        for X in (2, 10, 25):
            pos = pd.Series(np.where(s > X, 1.0, np.where(s < -X, -1.0, 0.0)), nl.index)
            V[f"5|X {X} {K}d"] = lambda c, pos=pos: daily(pos, nl, inl, c)
    # 3 gas-hour breadth
    ttf = gas()
    zones = ["DE_LU", "FR", "BE", "NL", "AT", "IT_NORD", "ES", "HU", "CZ"]
    z = p[zones].tz_convert(CET); zd = z.index.tz_localize(None).normalize()
    known = ttf.reindex(pd.date_range(ttf.index[0], ttf.index[-1])).ffill().shift(1)
    ref = known.reindex(zd - pd.Timedelta(days=1)).values      # close before the auction day
    # contract changes near month end: no profit is booked on the last three and first trading day changes
    ym = ttf.index.to_period("M").to_series(index=ttf.index)
    left = ym.groupby(ym.values).cumcount(ascending=False); first = ym.groupby(ym.values).cumcount()
    roll = (left <= 2) | (first == 0)
    for k in (2.0, 2.5):
        b = z.gt(k * pd.Series(ref, z.index), axis=0).where(z.notna()).mean(axis=1)
        b[np.isnan(ref)] = np.nan
        b = b.groupby(zd).mean(); b.index = b.index - pd.Timedelta(days=1)   # known on the auction day
        s = b.rolling(7).mean() - b.rolling(28).mean()
        s = (s / s.rolling(250).std()).reindex(ttf.index)
        for q in (0.5, 1.0):
            for H in (1, 5):
                raw = np.sign(s).where(s.abs() > q, 0.0)
                pos = raw.rolling(H).mean()          # H overlapping one-day tranches
                V[f"3|k {k} q {q} hold {H}d"] = lambda c, pos=pos: gas_pnl(pos, ttf, roll, c)
    return V


def gas_pnl(pos, ttf, roll, c):
    held = pos.shift(1).fillna(0)
    pnl = held * ttf.diff().where(~roll, 0.0) - c * held.diff().abs().fillna(0)
    d = pd.DataFrame({"pnl": pnl, "n": held.abs()})
    d = d[(held != 0) | (held.shift(1).fillna(0) != 0)]
    d.index = d.index.tz_localize(CET)
    return d


def score(d, imb=True):
    vol = d.n.sum() * (0.25 if imb else 1)
    return {"days": len(d), "net_eur": round(d.pnl.sum(), 1), "volume": round(float(vol), 1),
            "net_per_unit": round(d.pnl.sum() / vol, 3) if vol else None, "t": round(tstat(d.pnl), 2)}


def cut(d, stage, idea):
    if stage == "dev":
        return d[(d.index < SPLIT) & (d.index >= (START if idea != "3" else pd.Timestamp("2019-01-01", tz=CET)))]
    return d[d.index >= SPLIT]


if __name__ == "__main__":
    stage = sys.argv[1]; os.makedirs(OUT, exist_ok=True); V = build()
    cost = lambda k: COST_GAS if k[0] == "3" else COST_IMB
    if stage == "dev":
        r = {k: score(cut(f(cost(k)), "dev", k[0]), k[0] != "3") for k, f in V.items()}
        best = {i: max((k for k in r if k[0] == i), key=lambda k: r[k]["t"] if r[k]["t"] == r[k]["t"] else -99) for i in "12345"}
        json.dump({"versions": r, "chosen": best}, open(f"{OUT}/dev.json", "w"), indent=1)
        for k in r: print(("* " if k in best.values() else "  ") + k.ljust(26), r[k])
    else:
        best = json.load(open(f"{OUT}/dev.json"))["chosen"]; r = {}
        for i, k in best.items():
            d = cut(V[k](cost(k)), "unseen", i)
            r[k] = score(d, i != "3") | {"from": str(d.index.min())[:10], "to": str(d.index.max())[:10],
                     "net_at_double_cost": round(cut(V[k](2 * cost(k)), "unseen", i).pnl.sum(), 1),
                     "best_5_days": round(d.pnl.nlargest(5).sum(), 1)}
            print(k, r[k])
        json.dump(r, open(f"{OUT}/unseen.json", "w"), indent=1)
