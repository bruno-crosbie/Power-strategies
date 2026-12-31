"""Day-ahead forecasts of demand, wind and sun from the GFS run issued 06 UTC the day before. Refitted every quarter on the past only."""
import pandas as pd, numpy as np, glob, lightgbm as lgb, warnings; warnings.filterwarnings('ignore')
TZ = 'America/Chicago'
def gfs():
    d = pd.concat([pd.read_parquet(f) for f in glob.glob('data/gfs/[a-z].parquet')]).sort_values(['run', 'h']).drop_duplicates(['run', 'h'])
    N = sorted({c.rsplit('_', 1)[0] for c in d if c.endswith('_u')}); o = []
    for r, g in d.groupby('run'):
        g = g.set_index('h').reindex(range(24, 49, 3))
        if g.run.isna().sum() > 2: continue
        x = pd.DataFrame(index=np.arange(23, 49))
        for n in N:
            t = lambda a: np.interp(x.index, g.index, a)
            # mean flux of each 3-hour step from the 6-hour running means
            s = g[f'{n}_s'].values; fr = g.s_from.values; k = g.index.values; s3 = np.array([s[i] if k[i] - fr[i] == 3 else 2 * s[i] - s[i-1] for i in range(len(s)) if i or True]); s3[0] = s[0] if k[0] - fr[0] == 3 else s[0]
            x[f'{n}_s'] = np.interp(x.index + .5, k - 1.5, np.maximum(s3, 0)); x[f'{n}_w'] = t(np.hypot(g[f'{n}_u'], g[f'{n}_v'])); x[f'{n}_v'] = t(g[f'{n}_v']); x[f'{n}_t'] = t(g[f'{n}_t'] - 273.15); x[f'{n}_td'] = t(g[f'{n}_td'] - 273.15)
        x.index = r + pd.Timedelta('6h') + pd.to_timedelta(x.index, 'h'); x['run'] = r; o.append(x)
    x = pd.concat(o); l = x.index.tz_localize('UTC').tz_convert(TZ); x = x[(l.tz_localize(None).normalize() - x.run) == pd.Timedelta('1D')]; return x.drop(columns='run')
def table(T, X):
    """T: base table (UTC), X: weather at the same hours. Lags use data up to the end of two days before delivery."""
    D = X.copy(); l = D.index.tz_localize('UTC').tz_convert(TZ); D['h'], D['dow'], D['doy'] = l.hour, l.dayofweek, l.dayofyear
    from pandas.tseries.holiday import USFederalHolidayCalendar as H
    D['hol'] = pd.DatetimeIndex(l.tz_localize(None).normalize()).isin(H().holidays('2022-01-01', '2027-12-31')).astype(int); D['date'] = l.tz_localize(None).normalize()
    N = sorted({c.rsplit('_', 1)[0] for c in X}); tt = [f'{n}_t' for n in N if n in ('dallas', 'houston', 'sanantonio', 'mcallen', 'waco', 'midland')]; w = [.34, .28, .19, .06, .06, .07]
    D['T'] = sum(X[f'{n}_t'] * k for n, k in zip(('dallas', 'houston', 'sanantonio', 'mcallen', 'waco', 'midland'), w)); D['Td'] = sum(X[f'{n}_td'] * k for n, k in zip(('dallas', 'houston', 'sanantonio', 'mcallen', 'waco', 'midland'), w))
    g = D.groupby('date')['T']; D['Tmax'], D['Tmin'], D['Tavg'] = g.transform('max'), g.transform('min'), g.transform('mean')
    da = D.groupby('date')['T'].mean(); D['Tprev'] = D.date.map(da.shift(1)); D['hdd'] = (18 - D['T']).clip(lower=0); D['cdd'] = (D['T'] - 20).clip(lower=0)
    wn = ['sweetwater', 'panhandle', 'haskell', 'mccamey', 'coast', 'freer', 'midland']; D['wc'] = np.mean([np.clip((X[f'{n}_w'] - 3) / 9, 0, 1) ** 1.8 for n in wn], 0)
    sn = ['midland', 'mccamey', 'sweetwater', 'waco', 'freer', 'houston']; D['sc'] = np.mean([X[f'{n}_s'] for n in sn], 0)
    for c in ('load', 'wind', 'solar'):
        s = T[c]; cut = {}
        for lag in (48, 72, 168): D[f'{c}_l{lag}'] = s.reindex(D.index - pd.Timedelta(f'{lag}h')).values
        dm = s.groupby(s.index.tz_localize('UTC').tz_convert(TZ).tz_localize(None).normalize()).agg(['mean', 'max', 'min'])
        D[f'{c}_wk'] = D.date.map(dm['mean'].rolling(7, min_periods=4).mean().shift(2)); D[f'{c}_mx'] = D.date.map(dm['max'].rolling(45, min_periods=20).max().shift(2)); D[f'{c}_mn'] = D.date.map(dm['min'].rolling(14, min_periods=7).mean().shift(2))
    for c, k in (('load', 'load_wk'), ('wind', 'wind_mx'), ('solar', 'solar_mx')):
        for v in [f'{c}_l48', f'{c}_l72', f'{c}_l168', f'{c}_wk', f'{c}_mx', f'{c}_mn']:
            if v != k: D['r_' + v] = D[v] / D[k]
    # demand one week and two days before, adjusted for the change in temperature forecast
    for lag in (48, 168): D[f'dT{lag}'] = D['T'] - D['T'].reindex(D.index - pd.Timedelta(f'{lag}h')).values
    return D
PRM = dict(n_estimators=300, learning_rate=.06, num_leaves=31, min_child_samples=40, subsample=.7, subsample_freq=1, colsample_bytree=.5, reg_lambda=5, verbose=-1, n_jobs=3)
def features(D, c):
    b = ['h', 'dow', 'doy', 'hol']; X = [x for x in D if x not in ('date',)]
    if c == 'load': return b + [x for x in X if x.endswith('_t')] + ['T', 'Td', 'Tmax', 'Tmin', 'Tavg', 'Tprev', 'hdd', 'cdd', 'sc', 'wc'] + ['dT48', 'dT168', 'r_load_l48', 'r_load_l72', 'r_load_l168', 'r_load_mx', 'r_load_mn']
    if c == 'wind': return ['h', 'doy'] + [x for x in X if x.endswith('_w') and 'sun' not in x] + [x for x in X if x.endswith('_v')] + ['wc', 'T', 'r_wind_l48', 'r_wind_wk']
    return ['h', 'doy'] + [x for x in X if x.endswith('_s')] + ['sc', 'T', 'Td', 'r_solar_l48', 'r_solar_wk']
SCALE = dict(load='load_wk', wind='wind_mx', solar='solar_mx')
def ridge(D, tr, y, lam=3.):
    k = pd.DataFrame(dict(one=1., hdd=D.hdd, hdd2=(12 - D['T']).clip(lower=0), hdd3=(5 - D['T']).clip(lower=0), cdd=D.cdd, cdd2=(D['T'] - 28).clip(lower=0), prev=D.Tprev - 20, cprev=(D.Tprev - 25).clip(lower=0), td=(D.Td - 15).clip(lower=0), sun=D.sc / 500,
        sat=(D.dow == 5) * 1., sund=(D.dow == 6) * 1., hol=D.hol * 1., l48=D.r_load_l48 - 1, l168=D.r_load_l168 - 1, dT48c=D.dT48 * (D['T'] > 22), dT48h=D.dT48 * (D['T'] < 15), dT168c=D.dT168 * (D['T'] > 22), dT168h=D.dT168 * (D['T'] < 15)), index=D.index).fillna(0); m, s = k[tr].mean(), k[tr].std().replace(0, 1); m['one'], s['one'] = 0, 1; Z = (k - m) / s
    B = {}
    for h in range(24):
        i = tr & D.h.between(h - 1, h + 1) if 0 < h < 23 else tr & (D.h == h); A = Z[i].values; w = .5 ** ((D.date[i].max() - D.date[i]).dt.days.values / 365); P = np.eye(A.shape[1]) * lam; P[0, 0] = 0; B[h] = np.linalg.solve((A * w[:, None]).T @ A + P, (A * w[:, None]).T @ y[i].values)
    return lambda D_: (Z.loc[D_.index].values * np.array([B[h] for h in D_.h])).sum(1)
def walk(D, T, start='2024-01-01', end='2027-01-01', seeds=1):
    out = {}
    for c in ('load', 'wind', 'solar'):
        F = features(D, c); y = T[c].reindex(D.index) / D[SCALE[c]]; p = pd.Series(np.nan, D.index)
        for q in pd.date_range(start, end, freq='QS'):
            tr = (D.date < q - pd.Timedelta('3D')) & y.notna(); te = (D.date >= q) & (D.date < q + pd.offsets.QuarterBegin(1, startingMonth=1))
            if not te.any(): continue
            if c == 'load':   # straight-line model by hour first, so that extreme temperatures extrapolate; trees then fit what is left
                r = ridge(D, tr, y); base_ = pd.Series(r(D), D.index)
            else: base_ = pd.Series(0., D.index)
            w = .5 ** ((q - D.date[tr]).dt.days / 365)
            p[te] = np.mean([lgb.LGBMRegressor(**PRM, random_state=s).fit(D.loc[tr, F], (y - base_)[tr], sample_weight=w).predict(D.loc[te, F]) + base_[te] for s in range(seeds)], 0) * D.loc[te, SCALE[c]]
        out[c] = p.clip(lower=0)
    return pd.DataFrame(out).add_prefix('f_')
def base():
    T = pd.read_parquet('data/base.parquet'); T['load'] = T.L_ERCOT.fillna(T.E_load); T['wind'] = T.M_Wind.fillna(T.E_wind); T['solar'] = T.M_Solar.fillna(T.E_solar); T['da'], T['rt'], T['lam'] = T.da_HB_HUBAVG, T.rt_HB_HUBAVG, T['System Lamda']; return T
if __name__ == '__main__':
    T = base(); X = gfs(); D = table(T, X); f = walk(D, T); Q = pd.concat([D[['date', 'h', 'T', 'Tmin', 'Tmax', 'dow', 'hol', 'load_l48', 'wind_l48', 'solar_l48', 'load_wk']], f], axis=1); Q.to_parquet('data/quant.parquet')
    m = (Q.date >= '2024-01-01') & (Q.date < '2025-07-01')
    for c in ('load', 'wind', 'solar'):
        a = T[c].reindex(Q.index)[m]; e = Q[f'f_{c}'][m] - a; print(c, 'MAE', round(e.abs().mean()), 'share of mean %.3f' % (e.abs().mean() / a.mean()), 'bias', round(e.mean()), 'persistence', round((Q[f'{c}_l48'][m] - a).abs().mean()), len(a), 'missing', e.isna().sum())
    nl = (Q.f_load - Q.f_wind - Q.f_solar)[m]; an = (T['load'] - T.wind - T.solar).reindex(Q.index)[m]; print('net', (nl - an).abs().mean(), (nl-an).std()); print((nl-an).abs().groupby(nl.index.to_period('Q')).mean())
