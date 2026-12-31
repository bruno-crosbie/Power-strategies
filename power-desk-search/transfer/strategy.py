"""The New York congestion-neutral engine moved to other markets with its settings unchanged.

The forecast, risk model, hurdle rule and cap are imported from newyork/strategy.py. Only three things differ:
the list of zones, the cost per MWh, and the inputs. The drivers that name a New York interface or use the
New York load forecast are dropped, so the inputs are price history only.

  tx_neutral  8 ERCOT load zones and 5 trading hubs
  ne_neutral  the New England hub and 8 load zones

Orders for day D use day-ahead prices to D-1, real-time prices to D-2 and real-time hours 00-03 of D-1.
Bids close at 10:00 (ERCOT) and 10:00-10:30 (New England) on D-1, so every input is several hours old.
"""
import importlib.util, os
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MARKETS = {
    "tx_neutral": dict(prefix="tx", first="2011-01-01", cost=0.50, zones=["LZ_AEN", "LZ_CPS", "LZ_HOUSTON", "LZ_LCRA", "LZ_NORTH", "LZ_RAYBN",
                       "LZ_SOUTH", "LZ_WEST", "HB_HOUSTON", "HB_NORTH", "HB_SOUTH", "HB_WEST", "HB_HUBAVG"]),
    "ne_neutral": dict(prefix="ne", first="2019-06-01", cost=0.50, zones=[str(k) for k in range(4000, 4009)]),
}
DROP = ("b_ce", "b_li", "b_we", "b_load", "b_loadhi", "b_nyc", "b_longil", "b_shape")


def engine(m):
    """a private copy of the New York module with this market's zones, cost and price loader"""
    spec = importlib.util.spec_from_file_location("ny_" + m["prefix"], os.path.join(HERE, "..", "newyork", "strategy.py"))
    S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
    S.Z, S.NZ = m["zones"], len(m["zones"]); S.N = S.NZ * S.NH; S.FIRST = m["first"]
    S.COST_SUPPLY = S.COST_LOAD = m["cost"]

    def load(data_dir, end):
        idx = pd.date_range(m["first"], end); cols = pd.MultiIndex.from_product([S.Z, range(24)], names=["z", "h"]); P = {}
        for k in ("da", "rt"):
            x = pd.read_parquet(f"{data_dir}/{m['prefix']}_{k}.parquet"); x = x[x.z.isin(S.Z) & (x.d <= pd.Timestamp(end))]
            P[k] = x.pivot_table(index="d", columns=["z", "h"], values="p", aggfunc="mean").reindex(index=idx, columns=cols)
        one = pd.DataFrame(1.0, index=idx, columns=range(24))
        return (P["da"] - P["rt"]).fillna(0.0), P["da"].ffill().bfill().to_numpy(float), {c: one for c in ("nyiso", "nyc", "longil")}

    full = S.features

    def features(dart, da, lf):
        names = S.Z; alias = dict(zip(("CAPITL", "CENTRL", "LONGIL", "DUNWOD", "WEST", "GENESE"), range(6)))
        S.Z = list(alias) + [f"z{i}" for i in range(6, S.NZ)]        # the interface drivers need these labels; they are dropped below
        with np.errstate(all="ignore"):
            X, F, K = full(dart, da, lf)
        S.Z = names; keep = [i for i, k in enumerate(K) if k not in DROP]
        return X, F[:, :, keep], [K[i] for i in keep]

    S.load, S.features = load, features
    return S


def positions(data_dir, start, end, names=tuple(MARKETS)):
    return {k: engine(MARKETS[k])._walk(data_dir, start, end)[0]["ny_congestion_neutral"] for k in names}


def run(data_dir, start, end, names=tuple(MARKETS)):
    return {k: engine(MARKETS[k]).run(data_dir, start, end)["ny_congestion_neutral"] for k in names}
