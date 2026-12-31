"""Mark 8: buy 16:00-20:00 in the day-ahead auction and settle at the system price when the chance of a very tight day made on D-2 is 20% or more."""
import json
import numpy as np
import pandas as pd
from forecast import RAW, RES, OUT
from score import tstat
from model import UK

s = pd.read_parquet(RAW / "system.parquet").drop_duplicates("t").set_index("t")
a = pd.read_parquet(RAW / "auction.parquet").drop_duplicates("t").set_index("t").v
s.index, a.index = s.index.astype("datetime64[ns, UTC]"), a.index.astype("datetime64[ns, UTC]")
x = s[["sip"]].copy()
x["da"] = a.reindex(x.index.floor("h")).values
lt = x.index.tz_convert(UK)
x = x[(lt.hour >= 16) & (lt.hour < 20)]
d = x.dropna().groupby(x.dropna().index.tz_convert(UK).tz_localize(None).normalize()).agg(sip=("sip", "mean"), da=("da", "mean"), n=("sip", "size"))
d = d[d.n == 8]
q = pd.read_parquet(OUT / "scored.parquet")
q = q[(q.lead == 2) & (q.w >= 2023) & (q.date <= "2026-12-24")].set_index("date").join(d, how="inner")
q["pnl"] = q.sip - q.da - 1
r = {}
for name, m in (("very_20", q.very >= .2), ("every_day", q.very >= 0), ("tight_50", q.tight >= .5)):
    g = q[m]
    r[name] = dict(days=len(g), mean=float(g.pnl.mean()), t=float(tstat(g.pnl, g.index)[1]), win=float((g.pnl > 0).mean()), total=float(4 * g.pnl.sum()), best_day=float(g.pnl.max()), by_winter=g.groupby("w").pnl.agg(["size", "mean"]).round(2).T.to_dict())
r["levels"] = [dict(lo=lo, hi=hi, days=int(k.sum()), auction=float(q.da[k].mean()), system=float(q.sip[k].mean()), high=float((q.sip[k] > 200).mean())) for lo, hi in ((0, .02), (.02, .1), (.1, .3), (.3, .6), (.6, 1.01)) if (k := (q.tight >= lo) & (q.tight < hi)).any()]
json.dump(r, open(RES / "trade.json", "w"), indent=1)
print(json.dumps(r, indent=0))
