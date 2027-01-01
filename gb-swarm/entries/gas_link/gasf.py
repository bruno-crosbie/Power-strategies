"""Gas features for the two decisions. Each value carries the time it became public and is used only after that time."""
import numpy as np, pandas as pd

UK, H1 = "Europe/London", pd.Timedelta(hours=1)
EFF, INTENS, CPS = 0.50, 0.184, 18.0          # gas plant efficiency, t CO2 per MWh of gas, GB carbon tax GBP/t


def utc(local):
    return pd.DatetimeIndex(local).tz_localize(UK).tz_convert("UTC").tz_localize(None).as_unit("ns")


def asof(s, at):
    """Last value of s (index = public time) at each time in `at`."""
    i = np.searchsorted(s.index.as_unit("ns").asi8, pd.DatetimeIndex(at).as_unit("ns").asi8, side="right") - 1
    return np.where(i >= 0, s.to_numpy(float)[np.maximum(i, 0)], np.nan) if len(s) else np.full(len(at), np.nan)


def load(src):
    g = pd.read_parquet(f"{src}/plants/gas.parquet").set_index("day").gas.sort_index()
    g.index = g.index.as_unit("ns")
    c = pd.read_csv(f"{src}/plants/carbon.csv", parse_dates=["date"]).set_index("date").price.sort_index()
    avg = c.index.day == 1                                             # monthly or yearly averages: known a month later; auctions: next day
    c.index = pd.DatetimeIndex([d + (pd.DateOffset(months=1) if a else pd.Timedelta(days=1)) for d, a in zip(c.index, avg)]).as_unit("ns")
    return g, c.sort_index()


def fuel(g, c):
    """Running cost of a gas plant, indexed by the time the gas price of the day is final (08:30 UTC next morning, 30 min margin)."""
    s = g.copy()
    s.index = s.index + pd.Timedelta(hours=33)
    return pd.DataFrame({"gas": s, "cost": (s + (asof(c, s.index) + CPS) * INTENS) / EFF})


def system(src, at):
    """Forecast closing linepack less the last one of the day before, and demand forecast moves, mcm, as public at each time in `at` (UTC)."""
    v = pd.read_parquet(f"{src}/gas-balance/raw/vintages.parquet", filters=[("id", "in", ["PUBOB19", "PUBOB30"])])
    d = pd.read_parquet(f"{src}/gas-balance/raw/daily.parquet", filters=[("id", "==", "PUBOB36")])
    v = v[v.value > 0]
    for x in (v, d):
        x["pub"] = x.published.dt.tz_localize(None).astype("datetime64[ns]"); x["day"] = x.day.astype("datetime64[ns]")
    at = pd.DatetimeIndex(at).as_unit("ns")
    gd = pd.DatetimeIndex((at.tz_localize("UTC").tz_convert(UK).tz_localize(None) - 5 * H1).normalize()).as_unit("ns")
    o = pd.DataFrame({"at": at, "day": gd, "n": range(len(at))})

    def last(k, off=0):
        w = v[v.id == k][["pub", "day", "value"]].sort_values("pub") if k != "PUBOB36" else d[["pub", "day", "value"]].sort_values("pub")
        q = o.assign(day=(o.day + pd.Timedelta(days=off)).astype("datetime64[ns]")).sort_values("at")
        return pd.merge_asof(q, w, left_on="at", right_on="pub", by="day").sort_values("n").value.to_numpy()
    lp, dem = last("PUBOB30"), last("PUBOB19")
    return pd.DataFrame({"lp": lp - last("PUBOB30", -1), "lpl": lp, "dem": dem, "dem1": dem - last("PUBOB19", -1), "rev": dem - last("PUBOB36")})


def features(H, src, system_data=True):
    g, c = load(src)
    F = fuel(g, c)
    days = pd.DatetimeIndex(H.dd.unique())
    tA = utc(days - pd.Timedelta(days=1) + 9 * H1)
    tB = H.index.as_unit("ns") - pd.Timedelta(minutes=525)
    look = lambda s, at: asof(s.dropna(), at)
    roll = lambda n: F.gas.rolling(n, min_periods=max(n // 2, 1)).mean()
    lev = H.da.groupby(H.dd).mean().shift(1).rolling(7, min_periods=3).mean().clip(lower=20).reindex(days)
    A = pd.DataFrame(index=days)
    gas = look(F.gas, tA)
    A["g1"] = gas / look(F.gas.shift(1), tA) - 1
    A["g7"] = gas / look(roll(7), tA) - 1
    A["gm"] = 2 * (gas - look(roll(7), tA)) / lev
    A["g30"] = gas / look(roll(30), tA) - 1
    dm = H.da.groupby(H.dd).mean().reindex(days)
    eff = (dm.shift(1).rolling(3).mean() / look(F.cost, tA)).clip(-1, 4)
    A["eff"] = eff - eff.shift(1).rolling(45, min_periods=20).mean()
    B = pd.DataFrame(index=H.index)
    cost = pd.Series(look(F.cost, tB), H.index).clip(lower=10)
    e = (H.da / cost).clip(-1, 4)
    bl = ((H.hr + 1) % 24) // 4
    nb = e.groupby([H.dd, bl]).mean().unstack().rolling(30, min_periods=15).mean().shift(1).stack()
    B["eff"] = e - nb.reindex(pd.MultiIndex.from_arrays([H.dd, bl])).to_numpy()
    B["effl"] = e - 1
    ga = H.dd.map(pd.Series(gas, days))
    B["gnew"] = look(F.gas, tB) / ga - 1                               # gas price final since the auction; zero until it is out
    B["g7"] = H.dd.map(A.g7)
    if system_data:
        for X, at in ((A, tA), (B, tB)):
            s = system(src, at).set_index(X.index)
            X["lp"], X["lpl"] = s.lp / 10, (s.lpl - 349) / 12
            X["dem1"], X["rev"] = s.dem1 / 20, s.rev / 20
            n = pd.Series(s.dem).rolling(30 if X is A else 720, min_periods=15).mean()
            X["dem30"] = s.dem / n - 1
    return A.clip(-3, 3), B.clip(-3, 3)
