"""How often would today's Texas fleet run short? Delivery year 2027 under the weather of 2001 to 2024.
Demand: ERCOT's own hourly demand under each weather year, moved to the level metered in 2026. Wind and sun: learned from 2024-26 output and NASA reanalysis weather.
Plant: real daily availability from the unit records, drawn for the season and for how tight the day is. Batteries: discharged where they are needed most, within their energy."""
import numpy as np, pandas as pd, json, sys, lightgbm as lgb, warnings; warnings.filterwarnings('ignore')
from numba import njit, prange
from quant import base
from stack import GI
TZ = 'America/Chicago'; YRS = list(range(2001, 2025))
FLEET = dict(wind=40820., solar=42050., bat_mw=22690., bat_h=1.9)      # ERCOT outlook for January 2027 (installed); hours of storage from the unit records of October 2026
FIXED = dict(hydro=430., ties=720., emergency=6280., react=3000.)          # MW. emergency: contracts and reserves ERCOT can call; react: crypto-mining load that leaves at high prices (3.3 GW seen on 22 July 2026)

def local(ix): return ix.tz_localize('UTC').tz_convert(TZ).tz_localize(None)
def feats(W):
    l = local(W.index); X = pd.DataFrame(index=W.index); N = ['sweetwater', 'panhandle', 'haskell', 'mccamey', 'coast', 'freer', 'midland']
    for n in N: X[n] = W[f'{n}_w']; X[n + '_1'] = W[f'{n}_w'].shift(1)
    X['pc'] = np.mean([np.clip((W[f'{n}_w'] - 2.5) / 8, 0, 1) ** 1.8 for n in N], 0); X['h'], X['doy'] = l.hour, l.dayofyear; X['t'] = W.waco_t
    S = ['midland', 'mccamey', 'sweetwater', 'waco', 'freer', 'houston']; Y = pd.DataFrame({n: W[f'{n}_s'] for n in S}, W.index); Y['s'] = Y[S].mean(1); Y['cs'] = np.mean([W[f'{n}_cs'] for n in S], 0); Y['s_1'], Y['s1'] = Y.s.shift(1), Y.s.shift(-1); Y['h'], Y['doy'], Y['t'] = l.hour, l.dayofyear, W.midland_t
    return X, Y
def renewables():
    W = pd.read_parquet('data/power.parquet'); W = W[W.index >= '2000-12-31'].copy(); s = [c for c in W if c.endswith('_s') or c.endswith('_cs')]; W[s] = W[s].clip(lower=0).interpolate(limit=6)
    X, Y = feats(W); z = np.load('data/cube.npz'); d = pd.DatetimeIndex(z['days']); K = z['K']; T = base(); ins = {}
    for k, f in (('wind', 'Wind'), ('solar', 'Solar')):
        o = []
        for y in (2023, 2024, 2025):
            x = pd.read_excel(f'data/raw/WS_{y}.xlsx', engine='calamine', sheet_name=f'{f} Data'); c = [c for c in x if 'Installed, MW' in c and 'Output' not in c][0]; o.append(x.groupby(pd.to_datetime(x.Date).dt.normalize())[c].median())
        i = pd.concat(o); i[pd.Timestamp('2026-12-10')] = FLEET[k]; ins[k] = i[~i.index.duplicated()].sort_index().resample('D').mean().interpolate()
    ins['bat'] = None; out, res, chk = {}, {}, {}; lt = local(W.index); day = lt.normalize()
    for k, F in (('wind', X), ('solar', Y)):
        av = pd.Series(K[:, :, GI[k], 0].ravel(), pd.DatetimeIndex(np.repeat(d.values, 24)) + pd.to_timedelta(np.tile(np.arange(24), len(d)), 'h')); av = av[~av.index.duplicated()]
        y = pd.Series(av.reindex(lt).values / ins[k].reindex(day).values, W.index); tr = y.notna() & F.notna().all(axis=1); m = lgb.LGBMRegressor(n_estimators=350, learning_rate=.05, num_leaves=31, min_child_samples=60, subsample=.7, subsample_freq=1, colsample_bytree=.6, verbose=-1, n_jobs=4)
        cv = pd.Series(np.nan, W.index); q = lt.to_period('Q')
        for p in q[tr].unique(): a = tr & (q == p); cv[a] = m.fit(F[tr & (q != p)], y[tr & (q != p)]).predict(F[a])
        chk[k] = dict(r2=float(1 - ((cv - y)[tr] ** 2).sum() / ((y[tr] - y[tr].mean()) ** 2).sum()), mae=float((cv - y)[tr].abs().mean())); e = pd.DataFrame(dict(d=day, h=lt.hour, e=(y - cv).values))[tr.values].pivot_table(index='d', columns='h', values='e').dropna(); res[k] = e
        out[k] = pd.Series(m.fit(F[tr], y[tr]).predict(F), W.index).clip(0, 1)
    tw = {'dallas': .34, 'houston': .28, 'sanantonio': .19, 'mcallen': .06, 'waco': .06, 'midland': .07}; out['T'] = sum(W[f'{n}_t'] * k for n, k in tw.items()); o = pd.DataFrame(out); o['date'], o['h'] = day, lt.hour
    return o.drop_duplicates(['date', 'h']), res, chk
def demand():
    """ERCOT's demand per weather year, raised to the metered level of 2026 after removing the effect of 2026's own weather."""
    s = pd.read_parquet('data/loadwy.parquet').interpolate(); W = pd.read_parquet('data/power.parquet'); tw = {'dallas': .34, 'houston': .28, 'sanantonio': .19, 'mcallen': .06, 'waco': .06, 'midland': .07}
    t = sum(W[f'{n}_t'] * k for n, k in tw.items()); td = sum(W[f'{n}_td'] * k for n, k in tw.items()); F = pd.DataFrame(dict(t=t, td=td, t6=t.rolling(6).mean(), t24=t.rolling(24).mean(), t72=t.rolling(72).mean())); F.index = local(F.index); F = F[~F.index.duplicated()]; F['h'], F['m'], F['dow'] = F.index.hour, F.index.month, F.index.dayofweek
    f26 = s.loc[2026].copy(); f26.index = pd.MultiIndex.from_tuples([(m, d, h - 1) for m, d, h in f26.index]); X, y = [], []; wd = {(m, d): pd.Timestamp(2026, m, d).dayofweek for m, d, h in f26.index}
    for w in range(2001, 2025):
        x = F[F.index.year == w].copy(); x['dow'] = [wd.get((m, d), 0) for m, d in zip(x.index.month, x.index.day)]; X.append(x); y.append(f26[str(w)].reindex(pd.MultiIndex.from_arrays([x.index.month, x.index.day, x.index.hour])).values)
    X, y = pd.concat(X), np.concatenate(y); k = ~np.isnan(y); m = lgb.LGBMRegressor(n_estimators=400, learning_rate=.06, num_leaves=63, min_child_samples=50, verbose=-1, n_jobs=4).fit(X[k], y[k])
    T = base(); a = pd.Series(T['load'].values, local(T.index)); a = a[~a.index.duplicated()]; x = F[(F.index >= '2026-01-01') & (F.index < '2026-12-01')]; g = (a.reindex(x.index) - m.predict(x)).dropna(); add = np.zeros((13, 24)); hr = g.index.hour
    for k_, M in ((0, (1, 2, 12)), (1, (3, 4, 5)), (2, (6, 7, 8, 9)), (3, (10, 11))):
        i = g.index.month.isin(M)
        for q in M: add[q] = g[i].groupby(hr[i]).mean().reindex(range(24)).values
    f = s.loc[2027].copy(); f.index = pd.MultiIndex.from_tuples([(m, d, h - 1) for m, d, h in f.index]); ix = pd.MultiIndex.from_tuples([(t.month, t.day, h) for t in pd.date_range('2027-01-01', '2027-12-31') for h in range(24)]); f = f.reindex(ix).interpolate(); lift = np.array([add[m, h] for m, d, h in ix])
    print('lift, GW, by season', [round(add[q].mean() / 1e3, 1) for q in (1, 4, 7, 10)], 'spread of what is left', round(float((g - [add[m, h] for m, h in zip(g.index.month, hr)]).std()))); return f.add(lift, axis=0)
@njit
def dispatch(m, P, E, eta, T0=10):
    """m: hourly spare MW before batteries. Every day from 10:00 for 24 hours the batteries lift the lowest hours as far as their energy allows."""
    n = len(m); out = np.empty(n); soc = .5 * E; out[:T0] = m[:T0]; i = T0; ss = np.empty(n); ss[:T0] = soc
    while i < n:
        j = min(i + 24, n); lo, hi = -6e4, 6e4
        for _ in range(28):
            t = .5 * (lo + hi); s = soc; ok = True
            for k in range(i, j):
                if m[k] < t: s -= min(t - m[k], P)
                else: s = min(E, s + eta * min(m[k] - t, P))
                if s < 0: ok = False; break
            if ok: lo = t
            else: hi = t
        for k in range(i, j):
            if m[k] < lo: d = min(lo - m[k], P); soc -= d; out[k] = m[k] + d
            else: c = min(m[k] - lo, P, (E - soc) / eta); soc += eta * c; out[k] = m[k] - c
            ss[k] = soc
        i = j
    return out, ss
@njit(parallel=True)
def many(M, P, E, eta):
    o = np.empty_like(M)
    for i in prange(M.shape[0]): o[i] = dispatch(M[i], P, E, eta)[0]
    return o
def build(draws=30, seed=0):
    """Draws every random part once, so that scenarios are compared on the same luck."""
    g = np.random.default_rng(seed); R, res, chk = renewables(); L = demand(); z = np.load('data/cube.npz'); d = pd.DatetimeIndex(z['days']); K = z['K']; th = [GI[n] for n in ('nuclear', 'coal', 'cc', 'steam', 'gt')]
    a = pd.read_parquet('data/avail.parquet'); a = a[['nuclear', 'coal', 'cc', 'steam', 'gt']].fillna(0).sum(1); av = a.reindex(pd.DatetimeIndex(np.repeat(d.values, 24)) + pd.to_timedelta(np.tile(np.arange(24), len(d)), 'h')).interpolate(limit_direction='both').values.reshape(-1, 24); ld = K[:, :, :, 3].sum(2); nl = pd.Series((ld - K[:, :, GI['wind'], 0] - K[:, :, GI['solar'], 0]).max(1), d); rk = nl.rolling(45, center=True, min_periods=20).rank(pct=True).values; pk = np.array([av[i, np.argsort(-(ld[i] - K[i, :, 7, 0] - K[i, :, 8, 0]))[:6]].mean() for i in range(len(d))])
    doy = d.dayofyear.values; days = pd.date_range('2027-01-01', '2027-12-31'); H = len(days) * 24; Wn, Sn, Ld, Tm = [], [], [], []
    for y in YRS:
        x = R[R.date.dt.year == y].set_index(['date', 'h']); ix = pd.MultiIndex.from_product([[t.replace(year=y) for t in days], range(24)]); x = x[['wind', 'solar', 'T']].reindex(ix).interpolate(limit_direction='both'); Wn.append(x.wind.values); Sn.append(x.solar.values); Tm.append(x['T'].values.reshape(-1, 24).mean(1)); Ld.append(L[str(y)].values)
    assert not any(np.isnan(np.array(v)).any() for v in (Wn, Sn, Ld, Tm)), [np.isnan(np.array(v)).sum() for v in (Wn, Sn, Ld, Tm)]
    Wn, Sn, Ld, Tm = map(np.array, (Wn, Sn, Ld, Tm)); ew, es = res['wind'], res['solar']; A = np.empty((len(YRS), draws, len(days))); Ew, Es = np.empty((len(YRS), draws, H), 'f4'), np.empty((len(YRS), draws, H), 'f4'); dd = lambda a, b: np.minimum(np.abs(a - b), 365 - np.abs(a - b))
    n0 = nl.values; C = {}
    for t in range(len(days)):   # plant is brought back when it is needed: availability rises with the day's peak net demand; what is left is drawn from real days
        c = np.flatnonzero(dd(doy, t + 1) <= 28); b1, b0 = np.polyfit(n0[c], pk[c], 1); b1 = np.clip(b1, 0, .6); b0 = pk[c].mean() - b1 * n0[c].mean(); C[t] = (b0, b1, pk[c] - b0 - b1 * n0[c], n0[c].max())
    print('plant response, MW per MW of net demand', [round(C[t][1], 2) for t in (15, 105, 200, 290)]); TOP = np.quantile(pk, .995)
    for i in range(len(YRS)):
        n = (Ld[i] - FLEET['wind'] * Wn[i] - FLEET['solar'] * Sn[i]).reshape(-1, 24).max(1)
        pick3 = g.integers(0, 10**6, (len(days) // 3 + 1, draws))
        for t in range(len(days)): b0, b1, rs, mx = C[t]; A[i, :, t] = np.minimum(b0 + b1 * min(n[t], mx + 5e3) + rs[pick3[t // 3] % len(rs)], TOP)
        # plant faults last for days: each draw is held for three days
        for E, D in ((ew, Ew), (es, Es)):
            q = E.index.dayofyear.values
            for t in range(len(days)): c = np.flatnonzero(dd(q, t + 1) <= 30); D[i, :, t * 24:(t + 1) * 24] = E.values[c[g.integers(0, len(c), draws)]]
    return dict(W=Wn, S=Sn, L=Ld, T=Tm, A=A, Ew=Ew, Es=Es, chk=chk, days=days)
def cold(T, worst):
    """Extra plant lost in deep cold: none at a daily mean of -5C, `worst` at -10C (February 2021). The records of 2024-26 hold milder cold only."""
    return np.clip((-5 - T) / 5, 0, 1.3) * worst
def simulate(B, load=0., bat=1., hours=None, solar=1., wind=1., gas=0., worst=10e3, keep=.88, react=True):
    n, dr = B['A'].shape[:2]; H = B['L'].shape[1]; M = np.empty((n * dr, H))
    for i in range(n):
        A = np.repeat(B['A'][i] - cold(B['T'][i], worst)[None], 24, 1)
        for k in range(dr): M[i * dr + k] = A[k] + gas + FIXED['hydro'] + FIXED['ties'] + FLEET['wind'] * wind * np.clip(B['W'][i] + B['Ew'][i, k], 0, 1) + FLEET['solar'] * solar * np.clip(B['S'][i] + B['Es'][i, k], 0, 1) - B['L'][i] - load
    P = FLEET['bat_mw'] * bat * .9; E = FLEET['bat_mw'] * bat * (hours or FLEET['bat_h']) * keep; m = many(M, P, max(E, 1.), .86) if bat > 0 else M
    if react: m = m + np.clip((6000 - m) / 3000, 0, 1) * FIXED['react']
    e = m + np.where(m < 3000, 3680., 0) + 0; return m, e   # e: after ERCOT has used what it can call before an emergency
def stats(B, m, e):
    n, dr = B['A'].shape[:2]; mo = np.repeat(B['days'].month.values, 24); hr = np.tile(np.arange(24), len(B['days'])); q = e.reshape(n, dr, -1); al = q < 2500; sh = q < 1500; tight = m.reshape(n, dr, -1) < 6000
    peak = np.zeros((12, 24)); ld = B['L']
    for i in range(n):
        dm = ld[i].reshape(-1, 24).max(1)
        for k in range(12): t = np.flatnonzero(B['days'].month == k + 1); t = t[np.argmax(dm[t])]; peak[k] += al[i, :, t * 24:t * 24 + 24].mean(0) / n
    return dict(alert_hours=float(al.sum(2).mean()), shed_hours=float(sh.sum(2).mean()), shed_gwh=float(np.clip(1500 - q, 0, None).sum(2).mean() / 1e3), tight_hours=float(tight.sum(2).mean()), any_alert=float(al.any(2).mean()), any_shed=float(sh.any(2).mean()),
        month=[float(al[:, :, mo == k].sum(2).mean()) for k in range(1, 13)], month_any=[float(al[:, :, mo == k].any(2).mean()) for k in range(1, 13)], hour=[[float(tight[:, :, (mo == k) & (hr == h)].mean()) for h in range(24)] for k in range(1, 13)], alert_hour=[[float(al[:, :, (mo == k) & (hr == h)].mean()) for h in range(24)] for k in range(1, 13)], peakday=peak.round(5).tolist(), by_year={y: float(al[i].sum(1).mean()) for i, y in enumerate(YRS)}, by_year_tight={y: float(tight[i].sum(1).mean()) for i, y in enumerate(YRS)})
if __name__ == '__main__':
    B = build(int(sys.argv[1]) if len(sys.argv) > 1 else 30); print(B['chk']); pd.to_pickle({k: v for k, v in B.items()}, 'data/adequacy_draws.pkl')
    pk = B['L'].reshape(len(YRS), -1, 24).max(2); mo = B['days'].month.values; print('top plant', np.quantile(B['A'], [.05, .5, .95]).round()); print('median monthly peak', [int(np.median(pk[:, mo == k].max(1))) for k in range(1, 13)]); print('plant available by month', [int(np.median(B['A'][:, :, mo == k])) for k in range(1, 13)])
    s = stats(B, *simulate(B)); print({k: v for k, v in s.items() if k not in ('hour', 'alert_hour', 'peakday')}); print('Jan peak day', np.round(s['peakday'][0], 3), 'Feb', np.round(s['peakday'][1], 3))
