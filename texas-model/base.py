"""One row per UTC hour: demand, output by fuel, prices, system lambda, reserves, gas."""
import pandas as pd, numpy as np, zipfile, io, glob, warnings; warnings.filterwarnings('ignore')
from concurrent.futures import ProcessPoolExecutor
R = 'data/raw/'; TZ = 'America/Chicago'
def x1(f, **k):
    z = zipfile.ZipFile(R + f); return pd.read_excel(io.BytesIO(z.read(z.namelist()[0])), engine='calamine', sheet_name=None, **k)
def utc(ts, rep):
    """Local clock time to UTC. rep marks the second pass through the repeated hour in autumn."""
    return pd.DatetimeIndex(ts).tz_localize(TZ, ambiguous=~np.asarray(rep, bool), nonexistent='shift_forward').tz_convert('UTC').tz_localize(None)
def tidy(d):
    d = d.dropna(how='all'); i = next(k for k in range(len(d)) if d.iloc[k].notna().sum() > 3); h = d.iloc[i]; d = d.iloc[i+1:]; d.columns = [str(c).strip() for c in h]; return d.loc[:, [c for c in d.columns if c != 'nan']]
def spp(a):
    k, y = a; d = pd.concat(x1(f'{k}_{y}.zip').values()); d.columns = [str(c).strip() for c in d.columns]
    n = [c for c in d if c.startswith('Settlement Point') and 'Price' not in c and 'Type' not in c][0]; p = [c for c in d if 'Price' in c][0]; d = d[d[n].isin(['HB_HUBAVG', 'HB_NORTH', 'HB_WEST', 'HB_HOUSTON', 'HB_SOUTH'])]
    h = (d['Hour Ending'].astype(str).str[:2] if 'Hour Ending' in d else d['Delivery Hour']).astype(int) - 1
    r = [c for c in d if 'Repeated' in c or 'DST' in c]
    t = utc(pd.to_datetime(d['Delivery Date']) + pd.to_timedelta(h, 'h'), d[r[0]].eq('Y') if r else False)
    q = d['Delivery Interval'].astype(int).values if 'Delivery Interval' in d else 1
    return k, pd.DataFrame(dict(t=t, q=q, n=d[n].values, p=d[p].astype(float).values))
def lam(f):
    o = []
    for k, v in x1(f, header=None).items():
        if len(v) < 40 or v.shape[1] < 10: continue
        v = tidy(v); t = utc(pd.to_datetime(v['SCED Timestamp']), v['Repeated Hour Flag'].eq('Y'))
        o.append(v.assign(t=t).drop(columns=[c for c in v if c in ('Batch ID', 'SCED Timestamp', 'Repeated Hour Flag', 'BatchID')]).set_index('t').apply(pd.to_numeric, errors='coerce'))
    return pd.concat(o)
def mix(y):
    o = []
    for k, v in pd.read_excel(R + f'IntGenbyFuel{y}.xlsx' if y > 2024 else io.BytesIO(zipfile.ZipFile(R + 'FuelMixReport_PreviousYears.zip').read(f'IntGenbyFuel{y}.xlsx')), engine='calamine', sheet_name=None).items():
        if k not in 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split() or not len(v): continue
        c = [x for x in v.columns if x not in ('Date', 'Fuel', 'Settlement Type', 'Total')]
        m = v.melt(['Date', 'Fuel'], c, var_name='i', value_name='mw'); m['k'] = m.groupby(['Date', 'Fuel']).cumcount(); o.append((m, c))
    r = []
    for m, c in o:
        # columns run through the day in order; on clock-change days the day has 92 or 100 quarters
        for (d, f), g in m.groupby(['Date', 'Fuel']):
            x = pd.to_numeric(g.mw, errors='coerce').values; s = pd.Timestamp(d).tz_localize(TZ).tz_convert('UTC').tz_localize(None); n = int(((pd.Timestamp(d)+pd.Timedelta('1D')).tz_localize(TZ) - pd.Timestamp(d).tz_localize(TZ)) / pd.Timedelta('15min'))
            if len(x) > n: x = x[~np.isnan(x)] if (~np.isnan(x)).sum() == n else (x[:n] if n == 96 else x[:n])
            r.append(pd.DataFrame(dict(t=s + pd.to_timedelta(np.arange(len(x)) * 15, 'min'), f=f, mw=x)))
    d = pd.concat(r); d['t'] = d.t.dt.floor('h'); return d.groupby(['t', 'f']).mw.sum().unstack()   # MWh per quarter, summed = average MW
def load(y):
    d = x1(f'Native_Load_{y}.zip'); d = list(d.values())[0]; d.columns = [str(c).strip() for c in d.columns]; h = d.columns[0]
    s = d[h].astype(str); day = pd.to_datetime(s.str.extract(r'(\d+/\d+/\d+)')[0]); hr = s.str.extract(r' (\d+):')[0].astype(int) - 1; loc = day + pd.to_timedelta(hr, 'h'); rep = s.str.contains('DST') | loc.duplicated()
    return d.drop(columns=h).apply(pd.to_numeric, errors='coerce').set_index(utc(loc, rep)).add_prefix('L_')
def eia(f):
    e = pd.read_csv(f, low_memory=False, thousands=','); e = e[e['Balancing Authority'] == 'ERCO']; t = pd.to_datetime(e['UTC Time at End of Hour'], format='%m/%d/%Y %I:%M:%S %p') - pd.Timedelta('1h')
    c = {c: 'E_' + c.replace('Net Generation (MW) from ', '').replace(' (Adjusted)', '').split(' ')[0].lower() for c in e if '(Adjusted)' in c and 'from' in c}; c['Demand (MW) (Adjusted)'] = 'E_load'; c['Demand Forecast (MW)'] = 'E_fc'; c['Total Interchange (MW) (Adjusted)'] = 'E_ties'
    return e.set_index(pd.DatetimeIndex(t)).rename(columns=c)[list(dict.fromkeys(c.values()))].apply(pd.to_numeric, errors='coerce').T.groupby(level=0).first().T
if __name__ == '__main__':
    with ProcessPoolExecutor(3) as x:
        S = [x.submit(spp, (k, y)) for k in ('DAM', 'RTM') for y in (2023, 2024, 2025, 2026)]; A = [x.submit(lam, f) for f in ('ADD_2024.zip', 'ADD_2025.zip', 'ADD_2025b.zip', 'ADD_2026.zip')]
        M = [x.submit(mix, y) for y in (2023, 2024, 2025, 2026)]; L = [x.submit(load, y) for y in (2023, 2024, 2025, 2026)]; E = [x.submit(eia, f) for f in sorted(glob.glob(R + 'EIA930*'))]
        S = [s.result() for s in S]; A = pd.concat([a.result() for a in A]); M = pd.concat([m.result() for m in M]); L = pd.concat([l.result() for l in L]); E = pd.concat([e.result() for e in E])
    da = pd.concat([d for k, d in S if k == 'DAM']).pivot_table(index='t', columns='n', values='p').add_prefix('da_'); rq = pd.concat([d for k, d in S if k == 'RTM'])
    rt = rq.pivot_table(index='t', columns='n', values='p').add_prefix('rt_'); A.to_parquet('data/lambda5.parquet'); rq[rq.n == 'HB_HUBAVG'].to_parquet('data/rt15.parquet')
    print('adder columns', list(A)); num = A.groupby(A.index.floor('h')).mean()
    M.columns = ['M_' + c for c in M]
    h = pd.read_excel(R + 'RNGWHHDd.xls', sheet_name='Data 1', skiprows=2); h.columns = ['d', 'hh']; h = h.set_index(pd.to_datetime(h.d)).hh.dropna(); h.to_frame().to_parquet('data/hh.parquet')
    T = pd.concat([L[~L.index.duplicated()], M, da, rt, num, E[~E.index.duplicated()]], axis=1).sort_index(); T = T[(T.index >= '2023-01-01 06:00') & (T.index < '2027-01-01 06:00')]; T.to_parquet('data/base.parquet')
    print(T.shape)
