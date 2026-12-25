"""Checks made after scoring. None of these changes a verdict."""
from ideas import *

if __name__ == '__main__':
    A, E = load_texas(); a, z = '2026-04-01', '2026-12-31'
    for n, k in (('fixed rule', dict(floor=1, hedge=.1)), ('no hedge', dict(floor=1)), ('no floor or hedge', {})):
        p, v = texas((A, E), **k); print(n, {i: round(float(x), 3) for i, x in stats(window(p, a, z), window(v, a, z)).items()})
    for q in ('REGUP', 'REGDN', 'RRS', 'ECRS', 'NSPIN'):
        p, v = texas((A, E), floor=1, hedge=.1, products=[q]); r = stats(window(p, a, z), window(v, a, z)); print(q, round(r['net'], 2), round(r['t'], 2))
    p, v = texas((A, E), floor=1, hedge=.1); m = p.index.to_period('M')
    print((p.groupby(m).sum() / v.groupby(m).sum()).round(2).to_dict())
    p = window(p, a, z).values; rng = np.random.default_rng(1); n = len(p)
    b = [p[(rng.integers(0, n, n // 10 + 1)[:, None] + np.arange(10)).ravel()[:n] % n].mean() for _ in range(5000)]
    print('10-day block bootstrap, chance the mean is zero or less', np.mean(np.array(b) <= 0))
    d = pd.Timestamp('2026-06-10'); g = A.loc[d]; on = g.da >= 1  # one day by hand
    hand = (g.da - g.rt - .5)[on].sum() + sum(.1 * on.loc[h].sum() * (E.en_rt[d, h] - E.en_da[d, h] - .5) for h in range(24))
    print('hand check', round(hand, 4), round(texas((A, E), floor=1, hedge=.1)[0][d], 4))
    # neighbour rule with only information available at the time, one day by hand
    D = load_ne(); d = pd.Timestamp('2018-07-10'); s = 0
    for h in range(24):
        w = pd.concat([D.loc[(x, h)].to_frame().T for x in pd.date_range(d - pd.Timedelta(days=61), d - pd.Timedelta(days=2))]).astype(float)
        f = D.ny[d, h] + (w.rt - w.ny).clip(-100, 100).mean(); x = D.loc[(d, h)]
        s += (x.da - x.rt - 1) if x.da > f + .05 * max(abs(x.ny), 10) else 0
    print('hand check', round(s, 4), round(neighbour(D, win=60, band=.05, side='sell')[0][d], 4))
