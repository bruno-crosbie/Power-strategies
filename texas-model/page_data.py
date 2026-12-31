"""Everything the web page shows, written to docs/texas/model.json. No gas prices are written: they are not ours to publish."""
import pandas as pd, numpy as np, json, glob, warnings; warnings.filterwarnings('ignore')
from sced import GRID
from stack import G
C = [f'c{int(g)}' for g in GRID]; g_ = dict(G, HYDRO='nuclear', RENEW='nuclear'); F = ['wind', 'solar', 'nuclear', 'coal', 'cc', 'steam', 'gt', 'bat']
r = lambda x, n=0: [None if pd.isna(v) else (int(round(v)) if n == 0 else round(float(v), n)) for v in x]
def cur(a, b):
    a, b = pd.Timestamp(a), pd.Timestamp(b); o = []
    for f in sorted(glob.glob('data/sced/cur/*.parquet')):
        t = pd.Timestamp(f[-16:-8]); 
        if a + pd.Timedelta('55D') <= t <= b + pd.Timedelta('66D'): d = pd.read_parquet(f); o.append(d[(d.q >= a) & (d.q < b) & ~d.rep])
    d = pd.concat(o); d['g'] = d.type.map(g_); t = d.groupby('q')[['hsl_on', 'out']].sum().sum(axis=1); k = (t / t.rolling(9, center=True, min_periods=3).median()).round().clip(lower=1); n = d.select_dtypes('number').columns; d[n] = d[n].div(d.q.map(k), axis=0); return d
lam = pd.read_parquet('data/lambda5.parquet')['System Lamda']; lam = lam[~lam.index.duplicated()]; lam.index = (lam.index + pd.Timedelta('2min')).floor('5min'); lam = lam[~lam.index.duplicated()].tz_localize('UTC').tz_convert('America/Chicago').tz_localize(None); lam = lam[~lam.index.duplicated()].sort_index()
O = dict(grid=[float(x) for x in GRID], fuels=F)
# hours for the supply stack
P = [('2026-08-26 22:00', 'Batteries nearly empty'), ('2026-07-22 17:00', 'Record demand'), ('2026-01-28 07:00', 'Winter morning'), ('2026-03-23 20:00', 'Spring evening, high price'), ('2026-09-15 20:00', 'Ordinary evening'), ('2026-04-12 13:00', 'Sunny spring midday')]; O['hours'] = []
for t, n in P:
    t0 = pd.Timestamp(t); d = cur(t0.normalize(), t0.normalize() + pd.Timedelta('1D')); x = d[(d.q >= t0) & (d.q < t0 + pd.Timedelta('1h'))]; q = lam[(lam.index >= t0) & (lam.index < t0 + pd.Timedelta('1h'))].reindex(x.q.unique()); q0 = q.sub(q.median()).abs().idxmin(); x = x[x.q == q0]; s = x.groupby('g')[C + ['base', 'soc', 'socmax', 'hsl_off']].sum().reindex(F).fillna(0); cv = np.maximum.accumulate(s[C].values, 1); lo = cv[7, 0]; cv[7] -= lo; D = s.base.sum() - lo
    p = float(np.interp(D, cv.sum(0) + np.arange(len(GRID)) * 1e-6, GRID)); O['hours'].append(dict(t=str(q0)[:16], name=n, need=round(D), chg=round(-lo), price=round(float(lam[q0]), 1), model=round(p, 1), soc=round(s.soc['bat']), socmax=round(s.socmax['bat']), curves=[r(v) for v in cv])); print(q0, n, 'need', round(D), 'offered', round(cv[:, -1].sum()), 'lam', round(lam[q0], 1), 'model', round(p, 1), 'charge', round(-lo))
# nights for the replay
O['nights'] = []
for a, n in (('2026-08-26 12:00', '26 August 2026: batteries ran down before demand fell'), ('2026-07-22 12:00', '22 July 2026: record demand'), ('2026-10-07 12:00', '7 October 2026: autumn maintenance'), ('2026-01-28 00:00', '28 January 2026: cold morning')):
    a = pd.Timestamp(a); b = a + pd.Timedelta('20h'); d = cur(a, b); s = d.pivot_table(index='q', columns='g', values='out', aggfunc='sum').reindex(columns=F).fillna(0); soc = d[d.g == 'bat'].groupby('q')[['soc', 'socmax']].sum(); q = s.index[(s.index.minute % 15) == 0]; s, soc = s.loc[q], soc.loc[q]
    O['nights'].append(dict(name=n, t=[str(x)[:16] for x in q], out={f: r(s[f]) for f in F}, soc=r(soc.soc), socmax=r(soc.socmax), price=r(lam.reindex(q, method='nearest', tolerance=pd.Timedelta('10min')), 1))); print(n, len(q), 'soc', soc.soc.max().round(), soc.soc.min().round(), 'price', lam.reindex(q, method='nearest').max())
# what sets the price
g = pd.concat([pd.read_parquet(f'data/explain_{x}.parquet') for x in ('202401', '202507')]); m = g[[c for c in g if c.startswith('m_')]].fillna(0); m = m.T.groupby([g_[c[2:]] for c in m]).sum().T.reindex(columns=F).fillna(0); k = m.sum(axis=1) > 0; b = pd.cut(g.lam, [-1e4, 0, 20, 40, 100, 200, 1e4], labels=['Below 0', '0 to 20', '20 to 40', '40 to 100', '100 to 200', 'Above 200'])
O['margin'] = {}
for nm, w in (('2024', g.index < '2025-01-01'), ('2025', (g.index >= '2025-01-01') & (g.index < '2025-12-05 06:00')), ('2026', g.index >= '2025-12-05 06:00')):
    x = m[k & w].groupby(b[k & w]).mean(); O['margin'][nm] = dict(bands=list(x.index), n=[int(v) for v in b[k & w].value_counts().reindex(x.index)], share=[r(v, 3) for v in x.values]); h = k & w & (g.lam > 100); print(nm, 'share above $100', m[h].mean().round(2).to_dict(), int(h.sum()))
    O['margin'][nm]['above100'] = r(m[h].mean(), 3)
# batteries: size and use by month
a = pd.read_parquet('data/avail.parquet'); z = np.load('data/cube.npz'); d = pd.DatetimeIndex(z['days']); K = z['K']; mo = d.to_period('M'); bo = pd.DataFrame(K[:, :, 6, 3], d); lo = pd.DataFrame(K[:, :, :, 3].sum(2), d)
O['fleet'] = dict(m=[str(x) for x in sorted(set(mo))], peak=r(bo.max(axis=1).groupby(mo).max() / 1e3, 2), evening=r((bo[[19, 20, 21]].sum(axis=1).groupby(mo).sum() / lo[[19, 20, 21]].sum(axis=1).groupby(mo).sum()), 4)); print('battery peak', O['fleet']['peak'][::6], O['fleet']['peak'][-3:], 'evening share', O['fleet']['evening'][::6])
# tight hours by month and hour, test period; and the test itself
S = pd.read_parquet('data/scored.parquet'); S = S[S.date >= '2025-07-01']; mm = S.date.dt.month; T = S[S.rt > 100]; O['tight'] = [[int(((T.date.dt.month == i) & (T.h == h)).sum()) for h in range(24)] for i in range(1, 13)]; O['tight_days'] = [int(S[mm == i].date.nunique()) for i in range(1, 13)]; O['tight_n'] = len(T)
D = S.groupby('date')[['da', 'stack', 'rt']].mean(); O['daily'] = dict(d=[str(x)[:10] for x in D.index], da=r(D['da'], 1), stack=r(D['stack'], 1))
S['room_'] = S.room / 1e3; O['room_tight'] = float(T.room.median() / 1e3)
O['results'] = json.load(open('data/results.json')); O['first'] = {k: v for k, v in json.load(open('data/results_first.json')).items() if k in ('test',)}; O['adequacy'] = json.load(open('data/adequacy.json'))
json.dump(O, open('../docs/texas/model.json', 'w'), separators=(',', ':'), default=float); import os; print(os.path.getsize('../docs/texas/model.json') // 1024, 'KB')
