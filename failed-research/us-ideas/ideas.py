"""Five US power and gas ideas. Each function returns profit per day and volume per day for one version."""
import numpy as np, pandas as pd
IN = '/tmp/f5/'


def stats(pnl, vol, lags=5):
    """Net profit per unit, Newey-West t on daily profit (days without a trade count as zero), and tail checks."""
    p, v = pnl.fillna(0), vol.reindex(pnl.index).fillna(0)
    x = p.values; n = len(x); m = x.mean(); e = x - m
    s = (e @ e) / n + 2 * sum((1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n for k in range(1, lags + 1))
    V = v.sum() or np.nan
    b = p.sort_values().iloc[:-5]
    return dict(net=p.sum() / V, t=m / np.sqrt(s / n) if s > 0 else np.nan, ex5=b.sum() / v[b.index].sum() if v[b.index].sum() else np.nan,
                days=n, active=int((v > 0).sum()), worst=p.min(), total=p.sum())


def window(d, a, z):
    return d[(d.index >= pd.Timestamp(a)) & (d.index <= pd.Timestamp(z))]


# 1. Texas reserves: sell day-ahead reserve with no plant behind it, buy it back at the real-time reserve price
def load_texas():
    q = pd.read_parquet(IN + 'as_da.parquet'); P = ['REGUP', 'REGDN', 'RRS', 'ECRS', 'NSPIN']
    q = q[q.RepeatedHourFlag == 'N']
    q['date'] = pd.to_datetime(q.DeliveryDate, format='mixed'); q['h'] = q.HourEnding.str[:2].astype(int) - 1
    da = q.set_index(['date', 'h'])[P].astype(float).stack().rename('da')
    r = pd.read_parquet(IN + 'as_rt.parquet'); r = r[r.RepeatedHourFlag == 'N']
    r['date'] = pd.to_datetime(r.DeliveryDate, format='mixed'); r['h'] = r.DeliveryHour.astype(float).astype(int) - 1
    rt = r.assign(p=r.MCPC.astype(float)).groupby(['date', 'h', 'ASType']).p.mean().rename('rt')
    A = pd.concat([da, rt.rename_axis([None] * 3)], axis=1).dropna()
    A.index.names = ['date', 'h', 'k']
    e = []
    for f in ('en_da', 'en_rt'):
        x = pd.read_parquet(IN + f + '.parquet')
        nm = [c for c in x if c in ('SettlementPoint', 'SettlementPointName')][0]
        x = x[(x[nm] == 'HB_NORTH') & (x.RepeatedHourFlag == 'N')].copy()
        x['date'] = pd.to_datetime(x.DeliveryDate, format='mixed')
        x['h'] = (x.HourEnding.str[:2].astype(int) if 'HourEnding' in x else x.DeliveryHour.astype(float).astype(int)) - 1
        e.append(x.assign(p=x.SettlementPointPrice.astype(float)).groupby(['date', 'h']).p.mean().rename(f))
    return A, pd.concat(e, axis=1).dropna()


def texas(D, floor=0, hedge=0, products=None, cost=.5):
    A, E = D
    if products:
        A = A[A.index.get_level_values('k').isin(products)]
    on = (A.da >= floor).astype(float); g = on * (A.da - A.rt - cost)
    v = on.groupby(level=['date', 'h']).sum(); p = g.groupby(level=['date', 'h']).sum()
    p = p + hedge * v * (E.en_rt - E.en_da - cost).reindex(p.index).fillna(0)
    return p.groupby(level='date').sum(), v.groupby(level='date').sum()


# 2 and 3. New England hub and the New York price for the same border, posted before New England bids close
def load_ne(extra=None):
    x = pd.read_parquet(IN + 'ne.parquet')
    if extra is not None:
        x = pd.concat([x[x.date < extra.date.min()], extra])
    x = x.groupby(['date', 'h'])[['da', 'rt']].mean()
    n = pd.read_parquet(IN + 'ny.parquet', filters=[('zone', '==', 'NPX'), ('k', '==', 'da')])
    n['date'] = n.ts.dt.normalize(); n['h'] = n.ts.dt.hour
    n['late'] = ~((n.posted < n.date) & (n.posted.dt.hour + n.posted.dt.minute / 60 < 10))
    y = n.groupby(['date', 'h']).agg(ny=('p', 'mean'), late=('late', 'max'))
    return x.join(y, how='inner')


def neighbour(D, anchor='rt', win=60, band=.1, side='both', cost=1.):
    """Fair price = New York price + usual gap. Sell New England above fair by the band, buy below it."""
    W = D.unstack('h'); W = W.reindex(pd.date_range(W.index.min(), W.index.max()))
    gap = (W[anchor] - W['ny']).clip(-100, 100)
    u = gap.shift(2 if anchor == 'rt' else 1).rolling(win, min_periods=win // 2).mean()
    fair = W['ny'] + u; b = band * W['ny'].abs().clip(lower=10)
    s = (W['da'] > fair + b).astype(float) - (W['da'] < fair - b).astype(float)
    if side == 'sell':
        s = s.clip(lower=0)
    if side == 'always':  # benchmark: sell every hour the rule could have traded
        s = W['da'].notna().astype(float)
    s = s.where(fair.notna() & W['late'].eq(False), 0)
    p = s * (W['da'] - W['rt']) - s.abs() * cost
    k = W['da'].notna().any(axis=1)
    return p.sum(axis=1)[k], s.abs().sum(axis=1)[k]


def seam(D, thr=.2, narrow=False, side='both', cost=1.):
    """New York price jumps: sell the hours on yesterday's gas day (before 10:00), buy the hours on the new one."""
    W = D.unstack('h'); W = W.reindex(pd.date_range(W.index.min(), W.index.max()))
    m = W['ny'].mean(axis=1); j = m / m.shift(1) - 1
    s = (j > thr).astype(float) - (j < -thr).astype(float)
    if side == 'up':
        s = s.clip(lower=0)
    s = s.where(~W['late'].eq(True).any(axis=1) & W.index.month.isin([11, 12, 1, 2, 3]), 0)
    a, z = (range(5, 10), range(10, 15)) if narrow else (range(0, 10), range(10, 24))
    g = W['da'] - W['rt']; p = s * (g[list(a)].mean(axis=1) - g[list(z)].mean(axis=1)) - s.abs() * 2 * cost
    k = W['da'].notna().any(axis=1) & W.index.month.isin([11, 12, 1, 2, 3])
    return p[k].fillna(0), (s.abs() * 2)[k]


# 4. New York fear memory: day-ahead is dear after price spikes and cheap after a long calm
ZONES = ['CAPITL', 'CENTRL', 'DUNWOD', 'GENESE', 'HUD VL', 'LONGIL', 'MHK VL', 'MILLWD', 'N.Y.C.', 'NORTH', 'WEST']


def load_ny():
    n = pd.read_parquet(IN + 'ny.parquet', columns=['ts', 'zone', 'p', 'k'], filters=[('zone', 'in', ZONES)])
    n['date'] = n.ts.dt.normalize(); n['h'] = n.ts.dt.hour
    return n.groupby(['date', 'h', 'zone', 'k']).p.mean().unstack('k').dropna()


def fear(D, half=7, q=.8, peak=False, cost=1.):
    g = (D.rt - D.da).unstack('h'); lvl = D.da.unstack('h').mean(axis=1).unstack('zone')
    hit = g.clip(lower=0).mean(axis=1).unstack('zone') / lvl.rolling(60, min_periods=30).mean()
    idx = hit.ewm(halflife=half).mean()
    r = idx.rolling(365, min_periods=180).rank(pct=True).shift(2)  # real-time prices known to two days before
    s = (r >= q).astype(float) - (r <= 1 - q).astype(float)
    hs = list(range(7, 23)) if peak else list(range(24))
    d = -g[hs]; n = d.notna().sum(axis=1).unstack('zone'); d = d.sum(axis=1).unstack('zone')
    p = s * d - s.abs() * n * cost
    return p.mean(axis=1), (s.abs() * n).mean(axis=1)


# 5. Weekend gas package: Friday's Henry Hub price covers Saturday to Monday
def load_gas():
    h = pd.read_excel(IN + 'raw/hh.xls', sheet_name=1, skiprows=2); h.columns = ['date', 'p']
    return h.dropna().set_index('date').p


def weekend(p, rule='buy', mingap=3, thr=0., cost=.05):
    """Trade Friday's package against the next trading day's price. Profit in dollars per MMBtu."""
    gap = pd.Series(p.index, p.index).shift(-1).sub(pd.Series(p.index, p.index)).dt.days
    move = p / p.shift(1) - 1; nxt = p.shift(-1) - p
    if rule == 'season':  # sell the package in winter, when it carries cold risk, and buy it in the milder months
        s = pd.Series(np.where(p.index.month.isin([11, 12, 1, 2, 3]), -1., 1.), p.index)
    else:
        s = pd.Series(1., p.index) if rule == 'buy' else -np.sign(move).where(move.abs() > thr, 0)
    s = s.where((gap >= mingap) & (gap <= 5), 0)
    k = (gap >= 3) & (gap <= 5)
    return (s * nxt - s.abs() * cost)[k], s.abs()[k]
