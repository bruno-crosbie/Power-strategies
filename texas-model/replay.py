"""Does the shortage model agree with what happened? Runs the battery dispatch on real demand, wind, sun and plant of 2024-26, when no emergency was declared."""
import pandas as pd, numpy as np, sys
from adequacy import dispatch, local, FIXED
from quant import base
a = pd.read_parquet('data/avail.parquet'); T = base(); l = local(T.index); L = pd.Series(T['load'].values, l); L = L[~L.index.duplicated()]
th = a[['nuclear', 'coal', 'cc', 'steam', 'gt']].fillna(0).sum(1); d = pd.DataFrame(dict(th=th, ren=a.wind + a.solar, load=L.reindex(a.index), hyd=a.hydro, bat=a.bat, soc=a.soc, socmax=a.socmax)).dropna(subset=['load', 'th'])
d['spare'] = d.th + d.ren + FIXED['ties'] * 0 + d.hyd - d.load
for y in (2024, 2025, 2026):
    x = d[d.index.year == y]; P = x.bat.rolling(24 * 14, min_periods=1).max().median(); E = P * (1.9 if y == 2026 else 1.6) * .88; m, s = dispatch(x.spare.values, .9 * P, E, .86); m = pd.Series(m, x.index)
    print(y, 'battery MW', round(P), 'spare before batteries: hours<0', int((x.spare < 0).sum()), 'min', round(x.spare.min()), 'after: <2.5GW', int((m < 2500).sum()), 'alert (after 3.68 GW of emergency supply)', int((m < 2500 - 3680).sum()), '<6GW', int((m < 6000).sum()), 'min', round(m.min()), 'plant in peak-day', x.loc[x.load.idxmax()].round().to_dict()); print(m.groupby(m.index.date).min().nsmallest(6).round().to_dict())
