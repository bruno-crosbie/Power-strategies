"""One row per unit and half-hour: schedule, limit, metered output, offer and bid prices, accepted trades. Written per month to $PLANT_DATA/panel."""
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from fetch import DATA, months

KEY = ["u", "d", "sp"]


def month(m):
    f = DATA / "panel" / f"{m}.parquet"
    if f.exists():
        return m
    rd = lambda n: pd.read_parquet(DATA / n / f"{m}.parquet")
    x = rd("pn").rename(columns={"mw": "pn"}).merge(rd("mel").rename(columns={"mw": "mel"}), on=KEY, how="outer")
    o = rd("out")
    o["out"] = o.pop("mwh") * 2                                   # MWh per half-hour to average MW
    x = x.merge(o.drop_duplicates(KEY), on=KEY, how="outer").merge(rd("cash"), on=KEY, how="left")
    b = rd("bod")
    b["size"] = b.level.abs()
    up, dn = b[b.pair > 0], b[b.pair < 0]
    p1 = up[up.pair == 1].set_index(KEY).offer.rename("offer1")
    top = up.groupby(KEY).offer.max().rename("offer_max")
    b1 = dn[dn.pair == -1].set_index(KEY).bid.rename("bid1")
    x = x.merge(p1.reset_index(), on=KEY, how="left").merge(top.reset_index(), on=KEY, how="left").merge(b1.reset_index(), on=KEY, how="left")
    # average offer price to go from the schedule to the unit's limit, walking up the offer pairs in order
    room = x[KEY].assign(room=(x.mel - x.pn).clip(lower=0))
    w = up.sort_values(KEY + ["pair"]).merge(room, on=KEY)
    w["below"] = w.groupby(KEY)["size"].cumsum() - w["size"]
    w["take"] = np.minimum(w["size"], (w.room - w.below).clip(lower=0))
    w["cost"] = w["take"] * w.offer
    g = w.groupby(KEY)[["take", "cost"]].sum()
    g = g[g["take"] > 1]
    x = x.merge((g.cost / g["take"]).rename("offer_avg").reset_index(), on=KEY, how="left")
    for c in x.columns.difference(KEY):
        x[c] = x[c].astype("float32")
    x["sp"] = x.sp.astype("int8")
    x.to_parquet(f, index=False)
    return m


if __name__ == "__main__":
    (DATA / "panel").mkdir(exist_ok=True)
    ms = [f"{a:%Y-%m}" for a, _ in months()]
    ms = [m for m in ms if all((DATA / n / f"{m}.parquet").exists() for n in ("bod", "pn", "mel", "out", "cash"))]
    with ProcessPoolExecutor(3) as ex:
        for m in ex.map(month, ms):
            print(m, flush=True)
