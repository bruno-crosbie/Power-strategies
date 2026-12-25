"""Compare versions on the search period only. Later or earlier unseen prices are cut off before anything is computed."""
import itertools, sys, pandas as pd
from ideas import *


def grid(name, f, D, G, a, z):
    o = []
    for v in itertools.product(*G.values()):
        k = dict(zip(G, v)); p, q = f(D, **k); o.append({**k, **stats(window(p, a, z), window(q, a, z))})
    T = pd.DataFrame(o).sort_values('t', ascending=False); print(f'\n{name}: {len(T)} versions, {a} to {z}\n' + T.round(3).to_string(index=False))


def main(w):
    if '1' in w:
        A, E = load_texas(); c = pd.Timestamp('2026-03-31')
        D = (A[A.index.get_level_values(0) <= c], E[E.index.get_level_values(0) <= c])
        print(D[0].groupby(level='k').mean().round(2))
        grid('Texas reserves', texas, D, dict(floor=[0, 1, 2, 4], hedge=[0, .1, .25]), '2025-12-05', c)
    if '2' in w or '3' in w:
        D = load_ne(); d = D.index.get_level_values(0); D = D[(d >= '2020-10-01') & (d <= '2025-06-23')]
        grid('Neighbour price', neighbour, D, dict(anchor=['rt', 'da'], win=[30, 60], band=[.05, .1, .2], side=['both', 'sell']), '2021-01-01', '2025-06-23')
        grid('Gas-day seam', seam, D, dict(thr=[.1, .2, .3], narrow=[False, True], side=['both', 'up']), '2021-01-01', '2025-06-23')
    if '4' in w:
        D = load_ny(); d = D.index.get_level_values(0); D = D[(d >= '2020-10-01') & (d <= '2025-06-23')]
        grid('Fear memory', fear, D, dict(half=[3, 7, 14], q=[.7, .8, .9], peak=[False, True]), '2021-07-01', '2025-06-23')
    if '5' in w:
        p = load_gas(); p = p[p.index <= '2011-12-31']
        grid('Weekend gas, buy', weekend, p, dict(rule=['buy'], mingap=[3, 4]), '1997-01-01', '2011-12-31')
        grid('Weekend gas, season', weekend, p, dict(rule=['season'], mingap=[3, 4]), '1997-01-01', '2011-12-31')
        grid('Weekend gas, fade', weekend, p, dict(rule=['fade'], mingap=[3, 4], thr=[0, .02, .05]), '1997-01-01', '2011-12-31')


if __name__ == '__main__':
    main(sys.argv[1:] or list('12345'))
