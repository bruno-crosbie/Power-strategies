"""The Texas supply stack, built from the offers that every unit really made.

Supply at price p = sum over fuel groups of (capacity online) x (share of it offered at or below p).
  share curves   average of the last 28 disclosed days (offers are published 60 days late), same hour, gas groups moved with the gas price
  capacity online a commitment model: how much of each fleet is switched on for a given net demand
  held back      capacity kept for reserves or trapped by ramps and network limits, by hour, from the same 28 days
Demand to meet = demand - available wind and sun are treated as offers too, so negative prices and curtailment come out of the same balance.
"""
import numpy as np, pandas as pd, glob, os, warnings; warnings.filterwarnings('ignore')
from sced import GRID
from base import utc
TZ = 'America/Chicago'; NG = len(GRID)
G = {'NUC': 'nuclear', 'CLLIG': 'coal', 'CCGT90': 'cc', 'CCLE90': 'cc', 'SCGT90': 'gt', 'SCLE90': 'gt', 'DSL': 'gt', 'GSREH': 'steam', 'GSSUP': 'steam', 'GSNONR': 'steam', 'HYDRO': 'hydro', 'RENEW': 'hydro', 'PWRSTR': 'bat', 'ESR': 'bat', 'WIND': 'wind', 'PVGR': 'solar'}
N = ['nuclear', 'coal', 'cc', 'steam', 'gt', 'hydro', 'bat', 'wind', 'solar']; GI = {n: i for i, n in enumerate(N)}; GAS = [GI[x] for x in ('cc', 'steam', 'gt')]; COM = ['coal', 'cc', 'steam', 'gt']
C = [f'c{int(g)}' for g in GRID]

NUM = ['hsl_on', 'hsl_off', 'hsl_out', 'out', 'base', 'res', 'soc', 'lsl_on']; DUP = []
def cube(out='data/cube.npz'):
    """days x hours x groups: curves (mean of the quarter-hours) and capacity, on the local clock."""
    F = sorted(glob.glob('data/sced/cur/*.parquet')); days, S, K = [], [], []
    for f in F:
        d = pd.read_parquet(f); d = d[~d.rep]; d['g'] = d.type.map(G); d['d'] = d.q.dt.normalize(); d['h'] = d.q.dt.hour; n = d.groupby(['d', 'h']).q.nunique()
        # from February 2026 ERCOT lists every 5-minute run, and an extra run can land on the same quarter-hour: halve what was counted twice
        t = d.groupby('q')[['hsl_on', 'out']].sum().sum(axis=1); k = (t / t.rolling(9, center=True, min_periods=3).median()).round().clip(lower=1); DUP.append(int((k > 1).sum())); d[C + NUM] = d[C + NUM].div(d.q.map(k), axis=0)
        for c in ('hasl_on',): d[c] = d[c].fillna(0)
        a = d.groupby(['d', 'h', 'g'])[C + NUM].sum()
        for day in a.index.get_level_values(0).unique():
            x = a.loc[day].div(n.loc[day], axis=0, level=0); cv, kk = np.zeros((24, len(N), NG), 'f4'), np.full((24, len(N), 8), 0, 'f4')
            for (h, g), r in x.iterrows(): cv[h, GI[g]] = r.values[:NG]; kk[h, GI[g]] = r.values[NG:]
            miss = [h for h in range(24) if h not in x.index.get_level_values(0)]
            for h in miss: cv[h], kk[h] = cv[h - 1], kk[h - 1]
            days.append(day); S.append(cv); K.append(kk)
    o = np.argsort(days); days = np.array(days, 'M8[D]')[o]; u, i = np.unique(days, return_index=True); S, K = np.array(S)[o][i], np.array(K)[o][i]
    np.savez(out, days=u, S=S, K=K); print('cube', S.shape, 'quarters counted twice', sum(DUP), u[0], u[-1], 'gaps', int((np.diff(u) > np.timedelta64(1, 'D')).sum()))

Q0 = dict(gt=1.1, steam=.8, bat=1.1, held_hi=-5.0, start=15., span=35., sig=1.2, damp=.7)   # settings fixed on data before July 2025
class Stack:
    q = Q0
    def __init__(s, T, hh, lag=62, win=28, until=None):
        z = np.load('data/cube.npz'); s.days, s.S, s.K = pd.DatetimeIndex(z['days']), z['S'].astype('f8'), z['K'].astype('f8')
        if until is not None: k = s.days < until; s.days, s.S, s.K = s.days[k], s.S[k], s.K[k]
        s.lag, s.win = lag, win; s.hh = hh.reindex(pd.date_range(hh.index[0], '2027-02-01')).ffill()
        l = T.index.tz_localize('UTC').tz_convert(TZ); t = T.assign(date=l.tz_localize(None).normalize(), h=l.hour).drop_duplicates(['date', 'h']).set_index(['date', 'h']); s.T = t
        q = lambda c: t[c].unstack().reindex(s.days).reindex(columns=range(24)).interpolate(axis=1, limit_direction='both').values
        s.lam, s.load = q('lam'), q('load'); s.wind, s.solar = q('wind'), q('solar')
        s.cap = s.K[:, :, :, 0]                                   # online capacity (wind and sun: available output)
        s.sh = np.where(s.cap[..., None] > 1, s.S / np.maximum(s.cap[..., None], 1), 0)
        tot = s.S.sum(2); at = np.array([[np.interp(s.lam[i, h], GRID, tot[i, h]) for h in range(24)] for i in range(len(s.days))]); s.out = s.K[:, :, :, 3].sum(2)
        s.held = at - s.out                                        # offered at the clearing price but not running
        s.gap = s.out - s.load                                     # station load, losses, ties and battery charging not in demand
        s.res = s.load - s.wind_av() - s.solar_av()
        s.hhd = s.hh.shift(1).reindex(s.days).values
    def wind_av(s): return s.K[:, :, GI['wind'], 0]
    def solar_av(s): return s.K[:, :, GI['solar'], 0]
    def feats(s, nl, h, doy):
        """nl: n x 24 net demand. Returns features for every hour of the day."""
        mx, mn, me = nl.max(1, keepdims=True), nl.min(1, keepdims=True), nl.mean(1, keepdims=True); o = np.ones_like(nl)
        k = lambda x, a: np.maximum(x - a, 0)
        return np.stack([o, nl, k(nl, 45e3), k(nl, 55e3), mx * o, k(mx, 50e3) * o, k(mx, 60e3) * o, mn * o, me * o, np.cos(4 * np.pi * (doy - 107) / 365)[:, None] * o]   # maintenance season: mid April and mid October
                        + [np.broadcast_to((np.arange(24) == j) * 1., nl.shape) for j in range(1, 24)], -1)
    def fit(s, D):
        """Everything that was public at 09:00 the day before delivery day D."""
        last = D - pd.Timedelta(days=s.lag); w = np.flatnonzero((s.days <= last) & (s.days > last - pd.Timedelta(days=s.win))); y = np.flatnonzero((s.days <= last) & (s.days > last - pd.Timedelta(days=400)))
        if len(w) < s.win // 2: return None
        F = s.feats(s.res[y], None, s.days[y].dayofyear.values); X = F.reshape(-1, F.shape[-1]); sc = np.abs(X).max(0); sc[sc == 0] = 1; wt = np.repeat(.5 ** ((last - s.days[y]).days.values / 180), 24); Xs = X / sc
        A = (Xs * wt[:, None]).T @ Xs + np.diag(np.where(np.arange(X.shape[1]) == 0, 0, .003)) * wt.sum(); B, top, sd = {}, {}, {}
        for g in COM:
            c = s.cap[y, :, GI[g]].ravel(); B[g] = np.linalg.solve(A, (Xs * wt[:, None]).T @ c) / sc; top[g] = np.quantile(c, .999); sd[g] = np.std(X @ B[g] - c)
        r = dict(w=w, B=B, top=top, sd=sd, hh=s.hhd[w], wt=np.exp(-np.arange(len(w))[::-1] / 14.))
        b = s.K[:, :, GI['bat'], 0].max(1); o = np.flatnonzero((s.days <= last - pd.Timedelta(days=90)) & (s.days > last - pd.Timedelta(days=118))); g = np.median(b[w]) / np.median(b[o]) if len(o) > 7 else 1.1
        r['grow'] = float(np.clip(g, 1, 1.35)) ** (76 / 90); return r   # the battery fleet has grown since the disclosed days
    def curves(s, r, hhnow):
        """24 x groups x grid share curves for a day with gas at hhnow."""
        w, wt = r['w'], r['wt'] / r['wt'].sum(); sh = np.tensordot(wt, s.sh[w], 1)
        for g in GAS:
            a = np.zeros((24, NG))
            for i, k in enumerate(w):
                m = np.where((GRID > 0) & (GRID <= 150), GRID * (r['hh'][i] / hhnow) ** .8, GRID); m = np.maximum.accumulate(m)
                for h in range(24): a[h] += wt[i] * np.interp(m, GRID, s.sh[k, h, g])
            sh[:, g] = a
        return np.maximum.accumulate(sh, -1)
    def supply(s, r, hhnow, nl, wind, solar, doy, batcap=None):
        """nl etc: 24 values. Returns 24 x groups x grid MW offered, and the MW held back, for one day."""
        sh = s.curves(r, hhnow); w = r['w']; F = s.feats(nl[None], None, np.array([doy]))[0]; cap = np.zeros((24, len(N)))
        for g in COM: cap[:, GI[g]] = np.clip(F @ r['B'][g], .0, r['top'][g] * 1.02)
        for g in ('nuclear', 'hydro', 'bat'): cap[:, GI[g]] = np.tensordot(r['wt'] / r['wt'].sum(), s.cap[w][:, :, GI[g]], 1)
        cap[:, GI['bat']] *= s.q['bat'] * r['grow']
        if batcap: cap[:, GI['bat']] *= batcap
        cap[:, GI['wind']], cap[:, GI['solar']] = wind, solar
        # fleet that is off but can start: peakers and steam units, offered from 2.5 to 12 times the gas price plus $15 for the start
        tot = cap[..., None] * sh; off = np.average(s.K[w][:, :, :, 1], axis=0, weights=r['wt']); z = np.clip((GRID - s.q['start'] - 14 * hhnow) / (s.q['span'] * max(hhnow, 1.5)), 0, 1) ** .7
        on = np.average(s.cap[w], axis=0, weights=r['wt'])
        for g, f in (('gt', s.q['gt']), ('steam', s.q['steam'])): tot[:, GI[g]] += np.maximum(off[:, GI[g]] + on[:, GI[g]] - cap[:, GI[g]], 0)[:, None] * f * z
        held = np.average(np.clip(s.held[w], -8e3, 12e3), axis=0, weights=r['wt']); gap = np.average(s.gap[w], axis=0, weights=r['wt'])
        u = np.clip((nl - 45e3) / 15e3, 0, 1.5)   # reserves withheld grow when demand net of wind and sun is high
        return tot, held + gap + s.q['held_hi'] * 1e3 * u, cap
def clear(tot, d):
    """price where supply (grid) meets each demand in d"""
    return np.interp(d, np.maximum.accumulate(tot) + np.arange(NG) * 1e-3, GRID)
if __name__ == '__main__': cube()
