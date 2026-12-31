"""Clears the offers of each quarter-hour against the generation that ran, and compares with system lambda. Usage: explain.py first_day last_day"""
import pandas as pd, numpy as np, glob, sys, json, warnings; warnings.filterwarnings('ignore')
from sced import GRID
from base import utc
C = [f'c{int(g)}' for g in GRID]
def run(a, b):
    d = pd.concat([pd.read_parquet(f, columns=['q', 'rep', 'type', 'base', 'out'] + C) for f in sorted(glob.glob('data/sced/cur/*.parquet'))]); d = d[(d.q >= a) & (d.q < b)]; d['t'] = utc(d.q, d.rep)
    lam = pd.read_parquet('data/lambda5.parquet')['System Lamda']; lam.index = (lam.index + pd.Timedelta('2min')).floor('5min'); lam = lam[~lam.index.duplicated()]
    g = d.groupby('t')[C + ['base']].sum(); g['lam'] = lam.reindex(g.index); g = g.dropna(subset=['lam']); S = g[C].values; D = g.base.values
    g['p'] = [np.interp(D[i], np.maximum.accumulate(S[i]) + np.arange(len(GRID)) * 1e-6, GRID) for i in range(len(g))]
    # which fuel is moving at the clearing price: slope of each fuel's offers there
    i = np.clip(np.searchsorted(GRID, g.lam.values), 2, len(GRID) - 3); k = d.pivot_table(index='t', columns='type', values=C, aggfunc='sum').reindex(g.index)
    w = pd.DataFrame({f: k.xs(f, axis=1, level=1)[C].values[np.arange(len(g)), i + 1] - k.xs(f, axis=1, level=1)[C].values[np.arange(len(g)), i - 2] for f in d.type.unique()}, index=g.index).fillna(0).clip(lower=0); w = w.div(w.sum(1).replace(0, np.nan), axis=0)
    return g[['lam', 'p', 'base']].join(w.add_prefix('m_'))
def marks(g, hh):
    m = g.lam < 200; x = g[m]; gas = hh.shift(1).reindex(pd.date_range(hh.index[0], '2027-01-01')).ffill().reindex(x.index.normalize()).values
    from scipy.optimize import minimize
    r = minimize(lambda q: np.abs(q[0] * gas + q[1] - x.lam.values).mean(), [7, 5], method='Nelder-Mead'); e = x.p - x.lam
    return dict(quarters=len(g), rank=float(g.p.corr(g.lam, method='spearman')), mae=float(e.abs().mean()), plant=float(r.fun), heat_rate=float(r.x[0]), better=float(1 - e.abs().mean() / r.fun), median_error=float(e.median()), r2=float(1 - (e**2).sum() / ((x.lam - x.lam.mean())**2).sum()))
if __name__ == '__main__':
    a, b = sys.argv[1:3]; g = run(a, b); g.to_parquet(f'data/explain_{a[:4]}{a[5:7]}.parquet'); hh = pd.read_parquet('data/hh.parquet').hh; print(json.dumps(dict(all=marks(g, hh), before=marks(g[g.index < '2025-12-05'], hh), after=marks(g[g.index >= '2025-12-05 06:00'], hh)) if b > '2025-12-06' else marks(g, hh), indent=1))
