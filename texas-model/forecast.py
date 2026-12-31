"""Day-ahead run of the stack: only what was public at 09:00 Central the day before delivery. Writes one row per hour."""
import numpy as np, pandas as pd, sys
from concurrent.futures import ProcessPoolExecutor
from quant import base
from stack import *
M = 200
def setup(until):
    global s, Q, E, T, dates
    T = base(); T = T[T.index < until]; hh = pd.read_parquet('data/hh.parquet').hh; s = Stack(T, hh, until=pd.Timestamp(until[:10])); Q = pd.read_parquet('data/quant.parquet'); Q = Q[Q.index < until].drop_duplicates(['date', 'h'])
    a = T[['load', 'wind', 'solar']].reindex(Q.index); e = (Q.f_load - Q.f_wind - Q.f_solar) - (a.load - a.wind - a.solar)
    E = pd.DataFrame(dict(date=Q.date, h=Q.h, e=-e)).pivot(index='date', columns='h', values='e').interpolate(axis=1, limit_direction='both')   # actual minus forecast
    dates = [d for d in Q.date.unique()]; Q = Q.set_index(['date', 'h'])
def day(D):
    D = pd.Timestamp(D); r = s.fit(D)
    if r is None or D not in Q.index.get_level_values(0): return None
    q = Q.loc[D].reindex(range(24)).interpolate(limit_direction='both'); w = r['w']
    ra = lambda K, a: np.clip(np.nansum(K) / np.nansum(a), 1, 1.35)
    wind, solar = q.f_wind.values * ra(s.wind_av()[w], s.wind[w]), q.f_solar.values * ra(s.solar_av()[w], s.solar[w]); nl = q.f_load.values - wind - solar
    gas = s.hh.shift(1).get(D - pd.Timedelta('1D')); S, add, cap = s.supply(r, gas, nl, wind, solar, D.dayofyear)
    past = E[(E.index < D - pd.Timedelta('2D')) & (E.index >= D - pd.Timedelta('400D'))].dropna()
    if len(past) < 60: return None
    g = np.random.default_rng(int(D.value // 8.64e13)); k = g.integers(0, len(past), M); com = g.standard_t(6, M) * 1e3 * s.q['sig']
    P = np.stack([clear(S[h].sum(0), q.f_load.values[h] + add[h] + s.q['damp'] * past.values[k, h] + com) for h in range(24)])   # 24 x M
    p0 = np.array([clear(S[h].sum(0), q.f_load.values[h] + add[h]) for h in range(24)]); up = np.array([clear(S[h].sum(0), q.f_load.values[h] + add[h] + 3e3) for h in range(24)])
    F = lambda x: float(np.interp(x, GRID, np.arange(NG)))
    th = cap[:, 1:5].sum(1); full = np.stack([S[h].sum(0)[GRID.searchsorted(1000)] - q.f_load.values[h] - add[h] for h in range(24)])
    return pd.DataFrame(dict(date=D, h=range(24), p0=p0, med=np.median(P, 1), mean=P.mean(1), q10=np.quantile(P, .1, 1), q90=np.quantile(P, .9, 1), p100=(P > 100).mean(1), p200=(P > 200).mean(1), p500=(P > 500).mean(1), slope=up - p0, room=full, nl=nl, load=q.f_load.values, wind=wind, solar=solar, gas=gas, therm=th, T=q['T'].values, Tmin=q.Tmin.values, Tmax=q.Tmax.values, dow=q.dow.values, hol=q.hol.values))
if __name__ == '__main__':
    import json; Stack.q = {**Q0, **json.loads(sys.argv[4])} if len(sys.argv) > 4 else Q0
    a, b, out = sys.argv[1:4]; setup(str(pd.Timestamp(b).date()) + ' 05:00'); L = [d for d in dates if pd.Timestamp(a) <= d < pd.Timestamp(b)]
    with ProcessPoolExecutor(4) as x: o = [r for r in x.map(day, L, chunksize=8) if r is not None]
    o = pd.concat(o); o.to_parquet(out); print(len(o) // 24, 'days', o.date.min(), o.date.max())
