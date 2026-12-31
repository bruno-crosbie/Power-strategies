"""Scores the day-ahead run against prices, with simple rivals. Usage: score.py run.parquet first_day last_day"""
import numpy as np, pandas as pd, sys, json, lightgbm as lgb, warnings; warnings.filterwarnings('ignore')
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from quant import base
ST = ['p0', 'med', 'mean', 'q10', 'q90', 'p100', 'p200', 'slope', 'room']; FU = ['nl', 'load', 'wind', 'solar', 'gas', 'T', 'Tmin', 'Tmax', 'h', 'dow', 'hol', 'nlmax', 'nlmin', 'ramp', 'da1', 'da7', 'dam1', 'rtm2', 'rtmax2']
U = lambda x: np.arcsinh(np.asarray(x) / 30); I = lambda y: 30 * np.sinh(y)
def tab(f, until):
    d = pd.read_parquet(f); T = base(); T = T[T.index < until]; l = T.index.tz_localize('UTC').tz_convert('America/Chicago'); T['date'], T['h'] = l.tz_localize(None).normalize(), l.hour; T = T.drop_duplicates(['date', 'h']).set_index(['date', 'h'])
    ix = pd.MultiIndex.from_frame(d[['date', 'h']]); d['da'], d['rt'], d['lam'] = (T[c].reindex(ix).values for c in ('da', 'rt', 'lam')); g = lambda c, k: T[c].reindex(pd.MultiIndex.from_arrays([d.date - pd.Timedelta(days=k), d.h])).values
    d['da1'], d['da7'] = g('da', 1), g('da', 7); m = T.groupby('date')[['da', 'rt']].mean(); mx = T.groupby('date').rt.max(); d['dam1'] = d.date.map(m.da.shift(1)); d['rtm2'] = d.date.map(m.rt.shift(2)); d['rtmax2'] = d.date.map(mx.shift(2)); x = d.groupby('date').nl; d['nlmax'], d['nlmin'] = x.transform('max'), x.transform('min'); d['ramp'] = d.nl - x.shift(3).fillna(d.nl); c = ['da1', 'da7', 'dam1', 'rtm2', 'rtmax2'] + ST; d[c] = d[c].ffill().bfill(); return d
P = dict(n_estimators=350, learning_rate=.03, num_leaves=15, min_child_samples=40, subsample=.7, subsample_freq=1, colsample_bytree=.6, reg_lambda=5, verbose=-1, n_jobs=4)
def lin(d):
    X = pd.get_dummies(d.h, dtype=float); 
    for c in ('nl', 'gas', 'nlmax', 'nlmin'): X[c] = (d[c] - 3e4) / 1e4 if c != 'gas' else d.gas
    X['nl+'] = np.maximum(d.nl - 45e3, 0) / 1e4; X['a'], X['b'], X['c'] = U(d.da1), U(d.da7), U(d.dam1); X['g'] = X.nl * X.gas; return X.fillna(0)
def walk(d, a, b, w=.75):
    d = d.copy(); d['bl'] = pd.cut(d.h, [-1, 5, 9, 15, 18, 21, 24], labels=False)
    # level correction: weighted mean of the recent gaps between the auction and the stack, by part of the day, up to the auction for the day before
    e = (d.da - d.med).clip(-30, 30).groupby([d.date, d.bl]).mean().unstack(); c = e.shift(1).ewm(halflife=4, min_periods=3).mean().stack()
    d['stack'] = d.med + w * np.nan_to_num(c.reindex(pd.MultiIndex.from_frame(d[['date', 'bl']])).values); d['last'] = d.da1
    for c in ('linear', 'trees', 'trees_stack', 'rt_trees', 'rt_trees_stack', 'c100', 'l100', 's100', 'c200', 'l200', 's200'): d[c] = np.nan
    X = lin(d); rec = lambda q: .5 ** ((q - d.date).dt.days / 365)
    for q in pd.date_range(pd.Timestamp(a).to_period('Q').start_time, b, freq='QS'):
        tr = (d.date < q - pd.Timedelta('2D')) & d.da.notna() & d.rt.notna(); te = (d.date >= q) & (d.date < q + pd.DateOffset(months=3))
        if not te.any() or tr.sum() < 1500: continue
        wt = rec(q)[tr]; A = X[tr].values; B = np.linalg.solve((A * wt.values[:, None]).T @ A + np.eye(A.shape[1]) * .5, (A * wt.values[:, None]).T @ U(d.da[tr])); d.loc[te, 'linear'] = I(X[te].values @ B)
        for c, F, y in (('trees', FU, 'da'), ('trees_stack', FU + ST + ['stack'], 'da'), ('rt_trees', FU, 'rt'), ('rt_trees_stack', FU + ST + ['stack'], 'rt')): d.loc[te, c] = I(np.mean([lgb.LGBMRegressor(**P, random_state=r).fit(d.loc[tr, F], U(d[y][tr]), sample_weight=wt).predict(d.loc[te, F]) for r in range(2)], 0))
        for v in (100, 200):
            y = (d.rt[tr] > v).astype(int); cl = y.groupby([d.h[tr]]).mean(); n = y.groupby([d.h[tr]]).size(); d.loc[te, f'c{v}'] = d.h[te].map((cl * n + y.mean() * 60) / (n + 60))
            if y.sum() < 10: continue
            L = lambda z: np.column_stack([z.nl / 1e4, np.maximum(z.nl - 45e3, 0) / 1e4, z.ramp / 1e4, z.gas, U(z.da1), np.sin(2*np.pi*z.h/24), np.cos(2*np.pi*z.h/24)]); H = lambda z: np.column_stack([L(z), np.log((z[f'p{v}'] + .003) / (1.003 - z[f'p{v}'])), U(z['mean'])])
            for nme, fn in (('l', L), ('s', H)): m = LogisticRegression(C=1., max_iter=2000).fit(fn(d[tr]), y); d.loc[te, f'{nme}{v}'] = m.predict_proba(fn(d[te]))[:, 1]
    return d[(d.date >= a) & (d.date <= b)]
def tday(x): x = x.dropna(); return float(x.mean() / x.std() * len(x) ** .5)
def report(d):
    r = {}; y = d.dropna(subset=['da', 'stack', 'last', 'linear', 'trees']); r['days'] = int(y.date.nunique())
    r['da_mae'] = {c: float((y[c] - y.da).abs().mean()) for c in ('stack', 'last', 'linear', 'trees', 'trees_stack')}; r['da_mae_under100'] = {c: float((y[c] - y.da).abs()[y.da < 100].mean()) for c in r['da_mae']}
    e = {c: (y[c] - y.da).abs().groupby(y.date).mean() for c in r['da_mae']}; r['t_add'] = tday(e['trees'] - e['trees_stack']); r['t_vs_linear'] = tday(e['linear'] - e['stack'])
    z = d.dropna(subset=['rt', 'rt_trees']); r['rt_mae'] = {c: float((z[c] - z.rt).abs().mean()) for c in ('da', 'med', 'stack', 'rt_trees', 'rt_trees_stack')}
    for v in (100, 200):
        z = d.dropna(subset=['rt', f'c{v}', f'l{v}', f's{v}']); o = (z.rt > v).astype(float)
        if o.sum() < 3: continue
        b = {c: float(((z[c] - o) ** 2).mean()) for c in (f'c{v}', f'l{v}', f's{v}', f'p{v}')}; q = {c: ((z[c] - o) ** 2).groupby(z.date).mean() for c in b}
        r[f'tight{v}'] = dict(n=int(o.sum()), hours=len(o), brier_skill={c: 1 - b[c] / b[f'c{v}'] for c in b}, auc={c: float(roc_auc_score(o, z[c])) for c in b}, expected={c: float(z[c].sum()) for c in b}, t_vs_clim=tday(q[f'c{v}'] - q[f's{v}']), t_vs_logit=tday(q[f'l{v}'] - q[f's{v}']))
    return r
def trade(d, sig, thr, cost=1.0):
    """1 MW per hour in the auction, closed in real time: buy if it clears below the forecast less the threshold, sell if above."""
    z = d.dropna(subset=['da', 'rt', sig]); g = z[sig] - z.da; pos = np.sign(g) * (g.abs() > thr); pn = pos * (z.rt - z.da) - pos.abs() * cost; x = pn.groupby(z.date).sum(); s = x.sort_values(ascending=False); return dict(sig=sig, thr=thr, total=float(x.sum()), t=tday(x), hours=int(pos.abs().sum()), less5=float(s[5:].sum()), per=float(pn.sum() / max(pos.abs().sum(), 1)))
if __name__ == '__main__':
    f, a, b = sys.argv[1:4]; d = tab(f, str(pd.Timestamp(b).date() + pd.Timedelta('1D')) + ' 05:00')
    K = walk(d, a, b)
    r = report(K); print(json.dumps(r, indent=1, default=float)); K['blend'] = (K['rt_trees_stack'] + K['stack']) / 2
    for c in ('mean', 'med', 'rt_trees', 'rt_trees_stack', 'blend', 'stack', 'trees_stack'):
        for t in (3, 6, 10): print({k: round(v, 2) if isinstance(v, float) else v for k, v in trade(K, c, t).items()})
