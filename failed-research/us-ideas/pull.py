"""Download public prices to /tmp/f5. Prints row counts and dates only, never results."""
import requests, sys, zipfile, io, re, os, pandas as pd
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
OUT = '/tmp/f5/'
RT_AS = 25570  # NP6-796-ER, real-time reserve prices by 15 minutes
os.makedirs(OUT + 'raw', exist_ok=True)


def get(u, tries=4):
    for _ in range(tries):
        try:
            r = requests.get(u, timeout=90)
            if r.status_code == 200:
                return r.content
            if r.status_code in (403, 404):
                return None
        except requests.RequestException:
            pass
    print('failed', u)


def ny(a):
    kind, d = a
    b = get(f'https://mis.nyiso.com/public/csv/{kind}/{d:%Y%m}01{kind}_zone_csv.zip')
    if b is None:
        print('missing', kind, d.date()); return None
    z = zipfile.ZipFile(io.BytesIO(b)); o = []
    for i in z.infolist():
        x = pd.read_csv(z.open(i)).iloc[:, [0, 1, 3]]
        x.columns = ['ts', 'zone', 'p']
        x['posted'] = pd.Timestamp(*i.date_time)
        o.append(x)
    x = pd.concat(o); x['ts'] = pd.to_datetime(x.ts); x['k'] = 'da' if kind == 'damlbmp' else 'rt'
    return x


def smd(a):
    y, u = a
    b = get('https://www.iso-ne.com/static-assets/documents/' + u)
    d = pd.read_excel(io.BytesIO(b), sheet_name=1, engine='calamine')  # system sheet, hub prices
    d.columns = [c.strip().lower() for c in d.columns]
    he = d['hr_end'] if 'hr_end' in d else d['hour']
    he = pd.to_numeric(he.astype(str).str.extract(r'(\d+)')[0])
    return pd.DataFrame({'date': pd.to_datetime(d['date']), 'h': he.astype(int) - 1, 'da': d['da_lmp'], 'rt': d['rt_lmp']})


def ercot(rid, name):
    """Yearly history workbooks from the ERCOT public report list, one parquet per report."""
    L = requests.get('https://www.ercot.com/misapp/servlets/IceDocListJsonWS', params={'reportTypeId': rid}, timeout=60).json()
    o = []
    clean = lambda y: y.loc[:, y.columns.notna()].rename(columns=lambda c: str(c).replace(' ', ''))
    for e in L['ListDocsByRptTypeRes']['DocumentList']:
        e = e['Document']
        if not re.search('202[56]', e['FriendlyName']):
            continue
        b = get('https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=' + e['DocID'])
        z = zipfile.ZipFile(io.BytesIO(b)); n = z.namelist()[0]
        if n.endswith('csv'):
            o.append(clean(pd.read_csv(z.open(n))))
        else:
            for k, x in pd.read_excel(io.BytesIO(z.read(n)), sheet_name=None, header=None, engine='calamine').items():
                if k == 'Report Info':
                    continue
                i = x.index[x[0].astype(str).str.replace(' ', '').eq('DeliveryDate')]
                if len(i):
                    y = x.loc[i[0] + 1:].copy(); y.columns = x.loc[i[0]]; o.append(clean(y.dropna(subset=y.columns[:1])))
                elif 'Delivery Date' in x.iloc[0].astype(str).values:
                    y = x.iloc[1:].copy(); y.columns = x.iloc[0]; o.append(clean(y))
    d = pd.concat(o, ignore_index=True).astype(str)
    d.to_parquet(OUT + name + '.parquet'); print(name, d.shape, list(d.columns))


def main(what):
    if 'ercot' in what:
        with ProcessPoolExecutor(4) as x:
            list(x.map(ercot, (13091, RT_AS, 13060, 13061), ('as_da', 'as_rt', 'en_da', 'en_rt')))
    if 'ny' in what:
        ny_all()
    if 'ne' in what:
        ne_all()
    if 'hh' in what:
        open(OUT + 'raw/hh.xls', 'wb').write(get('https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls'))


def ny_all():
    ms = pd.date_range('2005-01-01', '2026-12-01', freq='MS')
    with ThreadPoolExecutor(6) as x:
        r = [q for q in x.map(ny, [(k, d) for d in ms for k in ('damlbmp', 'rtlbmp')]) if q is not None]
    n = pd.concat(r); n.to_parquet(OUT + 'ny.parquet'); print('NYISO', n.shape, n.ts.min(), n.ts.max())


def ne_all():
    F = {2014: '2015/05/2014_smd_hourly.xls', 2025: '100020/2025_smd_hourly.xlsx'}
    F.update({y: f'{y}/02/{y}_smd_hourly.xlsx' for y in range(2017, 2024)})
    with ThreadPoolExecutor(4) as x:
        s = pd.concat(x.map(smd, F.items()))
    s.to_parquet(OUT + 'ne.parquet'); print(s.groupby(s.date.dt.year).size().to_dict())


if __name__ == '__main__':
    main(sys.argv[1:] or ['ercot', 'ny', 'ne', 'hh'])
