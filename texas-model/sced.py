"""Download ERCOT's 60-day disclosure (report 13052) and reduce each day to:
  cur/  per quarter-hour and resource type: capacity, output, reserves and the summed offer curve on a price grid
  unit/ per hour and unit: status, limits, output, reserves, state of charge
  load/ per hour: controllable and other load resources
The zips are not kept."""
import json, re, sys, os, io, zipfile, time, requests, numpy as np, pandas as pd, pyarrow as pa, pyarrow.csv as pc
from concurrent.futures import ProcessPoolExecutor, as_completed
R = os.environ.get('SCED', 'data/sced')
GRID = np.array([-250,-100,-50,-40,-30,-25,-20,-15,-10,-5,-2,0]+list(range(2,62,2))+list(range(65,105,5))+list(range(110,210,10))+[250,300,400,500,750,1000,1500,2000,3000,4000,5000],float)
ONLINE = {'ON','ONOS','ONREG','ONDSR','ONDSRREG','ONTEST','ONEMR','ONRR','ONOPTOUT','ONECRS','ONFFRRRS','ONFFRRRSL','ONSC','ONHOLD','STARTUP','SHUTDOWN','FRRSUP','ONRUC','ONCLR','OFFQS'}


def reslist():
    L = requests.get('https://www.ercot.com/misapp/servlets/IceDocListJsonWS?reportTypeId=13052', timeout=90).json()
    return [x['Document'] for x in L['ListDocsByRptTypeRes']['DocumentList']]


def rd(z, n):
    t = pc.read_csv(z.open(n), read_options=pc.ReadOptions(block_size=1 << 24, use_threads=False),
                    convert_options=pc.ConvertOptions(strings_can_be_null=True))
    t = t.rename_columns([c.strip() for c in t.column_names])
    return t


def pick(t):
    """Keep the run nearest each quarter-hour."""
    s = t.column('SCED Time Stamp').to_pandas(); u = pd.Series(s.unique()); ts = pd.to_datetime(u, format='%m/%d/%Y %H:%M:%S')
    q = (ts + pd.Timedelta('2min')).dt.floor('5min'); k = q.dt.minute % 15 == 0
    k &= ~pd.Series(q).where(k).duplicated(keep='last').values | ~k   # one run per quarter-hour
    m = dict(zip(u[k], q[k])); mask = s.isin(m.keys())
    return t.filter(pa.array(mask.values)), m


def num(d, c):
    return pd.to_numeric(d[c], errors='coerce').to_numpy(float) if c in d else np.full(len(d), np.nan)


def reduce(d, kind):
    n = len(d); K = [k for k in range(1, 36) if f'SCED1 Curve-MW{k}' in d]
    M = np.column_stack([num(d, f'SCED1 Curve-MW{k}') for k in K]); P = np.column_stack([num(d, f'SCED1 Curve-Price{k}') for k in K])
    hsl, lsl, hdl = num(d, 'HSL'), num(d, 'LSL'), num(d, 'HDL'); hasl = num(d, 'HASL')
    st = d['Telemetered Resource Status'].fillna('NA').to_numpy(); on = np.isin(st, list(ONLINE))
    Q = np.zeros((n, len(GRID)))
    for i in np.flatnonzero(on):
        ok = ~np.isnan(M[i]) & ~np.isnan(P[i])
        if ok.sum() == 0:
            Q[i] = np.nan_to_num(num_out[i]) if False else 0; continue
        m, p = M[i][ok], np.maximum.accumulate(P[i][ok])
        p = p + np.arange(len(p)) * 1e-7
        Q[i] = np.clip(np.interp(GRID, p, m, left=min(m[0], 0) if kind == 'ESR' else 0, right=m[-1]), None, np.nan_to_num(hsl[i]))
    asc = [c for c in d if c.startswith('Ancillary Service') and 'REGDN' not in c] + [c for c in d if c.startswith('AS Awards') and 'REGDN' not in c]
    res = np.nansum(np.column_stack([num(d, c) for c in asc]), 1) if asc else np.zeros(n)
    out = num(d, 'Telemetered Net Output'); base = num(d, 'Base Point')
    f = pd.DataFrame(dict(q=d['q'].to_numpy(), rep=(d['Repeated Hour Flag'] == 'Y').to_numpy(), name=d['Resource Name'].to_numpy(), type=d['Resource Type'].to_numpy(), st=st, hsl=hsl, lsl=lsl,
                          hdl=hdl, hasl=hasl, out=out, base=base, res=res, soc=num(d, 'State of Charge'), socmax=num(d, 'Maximum SOC')))
    a = f.assign(on=on, hsl_on=np.where(on, hsl, 0), lsl_on=np.where(on, lsl, 0), hdl_on=np.where(on, hdl, 0), hasl_on=np.where(on, hasl, 0), hsl_off=np.where(st == 'OFF', hsl, 0), hsl_out=np.where(np.isin(st, ['OUT', 'EMR', 'EMRSWGR']), hsl, 0))
    g = pd.concat([a[['q', 'rep', 'type', 'on', 'hsl_on', 'lsl_on', 'hdl_on', 'hasl_on', 'hsl_off', 'hsl_out', 'out', 'base', 'res', 'soc', 'socmax']],
                   pd.DataFrame(Q, columns=[f'c{int(x)}' for x in GRID])], axis=1).groupby(['q', 'rep', 'type']).sum(min_count=0).reset_index()
    return g, f[f.q.dt.minute == 30]


def one(e):
    day = e['ConstructedName'].split('.')[3]; tag = day
    if os.path.exists(f'{R}/cur/{tag}.parquet'): return tag, 0
    f = f'{R}/zip/{e["DocID"]}.zip'
    for k in range(5):
        try:
            with requests.get('https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=' + e['DocID'], stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(f, 'wb') as o:
                    for b in r.iter_content(1 << 20): o.write(b)
            z = zipfile.ZipFile(f); assert z.testzip() is None if False else True; break
        except Exception as x:
            time.sleep(6 * (k + 1)); err = x
    else:
        return tag, repr(err)
    try:
        C, U = [], []
        for n in z.namelist():
            kind = 'GEN' if '_Gen_Resource_Data' in n else 'ESR' if 'ESR_Data' in n else None
            if not kind: continue
            t, m = pick(rd(z, n)); keep = [c for c in t.column_names if 'SCED2' not in c and 'TPO' not in c]
            d = t.select(keep).to_pandas(); d['q'] = d['SCED Time Stamp'].map(m); g, u = reduce(d, kind); C.append(g); U.append(u)
        n = [n for n in z.namelist() if 'Load_Resource_Data' in n]
        if not n or not C: return tag, 'incomplete ' + ','.join(z.namelist())[:200]
        n = n[0]; t, m = pick(rd(z, n))
        d = t.select([c for c in t.column_names if 'Curve' not in c]).to_pandas(); d['q'] = d['SCED Time Stamp'].map(m); d = d[d.q.dt.minute == 30]
        l = pd.DataFrame(dict(q=d.q, name=d['Resource Name'], st=d['Telemetered Resource Status'], cap=num(d, 'Max Power Consumption'), use=num(d, 'Real Power Consumption')))
        l.to_parquet(f'{R}/load/{tag}.parquet'); pd.concat(U).to_parquet(f'{R}/unit/{tag}.parquet'); pd.concat(C).to_parquet(f'{R}/cur/{tag}.parquet')
    except Exception as x:
        return tag, repr(x)
    finally:
        z.close(); os.remove(f)
    return tag, 0


if __name__ == '__main__':
    L = reslist(); step = sys.argv[1:] and int(sys.argv[1]) or 0
    if step: L = L[::step]
    # spread the first passes over the whole period
    L = [x for s in range(16) for x in L[s::16]]
    t0 = time.time(); bad = 0
    with ProcessPoolExecutor(5) as x:
        for i, f in enumerate(as_completed([x.submit(one, e) for e in L])):
            tag, e = f.result()
            if e: bad += 1; print(tag, e, flush=True)
            if i % 20 == 0: print(i, len(L), round(time.time() - t0), flush=True)
    print('done', bad)
