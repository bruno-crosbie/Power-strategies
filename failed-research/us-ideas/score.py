"""Score the fixed versions once on unseen prices."""
import json, pandas as pd
from ideas import *


def report(name, f, D, k, spans, costkey='cost', c0=1.):
    p, v = f(D, **k); p2, v2 = f(D, **{**k, costkey: 2 * c0})
    cut = lambda s: pd.concat([window(s, a, z) for a, z in spans])
    P, V = cut(p), cut(v); r = stats(P, V); h = len(P) // 2
    r['halves'] = [stats(P[:h], V[:h])['net'], stats(P[h:], V[h:])['net']]
    r['double_cost'] = stats(cut(p2), cut(v2))['net']; r['span'] = [str(P.index[0].date()), str(P.index[-1].date())]
    r['years'] = {str(y): round(float(g.sum() / V[g.index].sum()), 3) if V[g.index].sum() else None for y, g in P.groupby(P.index.year)}
    r['pass'] = bool(r['t'] > 2 and r['ex5'] > 0 and min(r['halves']) > 0)
    print(name, json.dumps(r, default=lambda x: round(float(x), 4))); return r


if __name__ == '__main__':
    R = {}
    R['1 Texas reserves'] = report('1', texas, load_texas(), dict(floor=1, hedge=.1), [('2026-04-01', '2026-12-31')], c0=.5)
    old = [('2014-01-01', '2014-12-31'), ('2017-01-01', '2020-09-30')]
    N = load_ne(); s = dict(anchor='rt', win=60, band=.05, side='sell'); g = dict(thr=.3, narrow=False, side='both')
    R['2 Neighbour price'] = report('2', neighbour, N, s, old)
    R['2 benchmark: sell every hour'] = report('2 all', neighbour, N, {**s, 'side': 'always'}, old)
    # corrected after scoring: the first benchmark never traded (band of -99 cancelled itself); no rule changed
    R['2 Neighbour price']['pass'] = bool(R['2 Neighbour price']['pass'] and R['2 Neighbour price']['net'] > R['2 benchmark: sell every hour']['net'])
    R['3 Gas-day seam'] = report('3', seam, N, g, old)
    R['4 Fear memory'] = report('4', fear, load_ny(), dict(half=3, q=.9, peak=True), [('2006-01-01', '2020-09-30')])
    R['5 Weekend gas'] = report('5', weekend, load_gas(), dict(rule='buy', mingap=4), [('2012-01-01', '2026-12-31')], c0=.05)
    n = pd.read_parquet('/mnt/project-files/us-power/round2/new_prices.parquet'); n = n[(n.m == 'ISONE') & (n.date >= '2025-06-24')][['date', 'h', 'da', 'rt']]
    M = load_ne(n); late = [('2025-06-24', '2026-12-31')]
    R['2 used prices 2025-26'] = report('2 late', neighbour, M, s, late)
    R['2 benchmark, used prices 2025-26'] = report('2 all late', neighbour, M, {**s, 'side': 'always'}, late)
    R['2 used prices 2025-26']['pass'] = bool(R['2 used prices 2025-26']['pass'] and R['2 used prices 2025-26']['net'] > R['2 benchmark, used prices 2025-26']['net'])
    R['3 used prices 2025-26'] = report('3 late', seam, M, g, late)
    json.dump(R, open('results.json', 'w'), indent=1, default=lambda x: round(float(x), 4))
