"""GFS 1-degree forecast issued 06 UTC the day before delivery, at the 12 weather points, 3-hourly steps f024 to f048."""
import requests, re, sys, os, numpy as np, pandas as pd, eccodes as ec
from concurrent.futures import ThreadPoolExecutor
sys.argv = sys.argv
P = {'dallas':(32.8,-96.9),'houston':(29.8,-95.4),'sanantonio':(29.5,-98.5),'mcallen':(26.2,-98.2),'waco':(31.5,-97.2),'midland':(32.0,-102.1),
     'sweetwater':(32.3,-100.4),'panhandle':(35.2,-101.5),'haskell':(33.2,-99.5),'mccamey':(31.1,-102.4),'coast':(27.2,-97.7),'freer':(27.8,-98.7)}
W = {'TMP:2 m above ground':'t','DPT:2 m above ground':'td','UGRD:100 m above ground':'u','VGRD:100 m above ground':'v','DSWRF:surface':'s'}
S = requests.Session(); S.mount('https://', requests.adapters.HTTPAdapter(pool_maxsize=64, max_retries=4))
B = 'https://noaa-gfs-bdp-pds.s3.amazonaws.com/'
def val(b):
    h = ec.codes_new_from_message(b); a = ec.codes_get_values(h).reshape(181, 360); ec.codes_release(h); o = {}
    for n, (la, lo) in P.items():
        y = 90 - la; x = lo % 360; i, j = int(y), int(x); f, g = y - i, x - j
        o[n] = (1-f)*((1-g)*a[i,j]+g*a[i,(j+1)%360]) + f*((1-g)*a[i+1,j]+g*a[i+1,(j+1)%360])
    return o
def step(a):
    run, h = a; u = f'{B}gfs.{run:%Y%m%d}/06/atmos/gfs.t06z.pgrb2.1p00.f{h:03d}'
    r = S.get(u + '.idx', timeout=60)
    if r.status_code != 200: return None
    L = [l.split(':') for l in r.text.splitlines()]; o = dict(run=run, h=h)
    for i, l in enumerate(L):
        k = l[3] + ':' + l[4]
        if k not in W: continue
        b = S.get(u, headers={'Range': f'bytes={l[1]}-{int(L[i+1][1])-1 if i+1 < len(L) else ""}'}, timeout=60).content
        if W[k] == 's': o['s_from'] = int(re.match(r'(\d+)-', l[5])[1])
        for n, v in val(b).items(): o[f'{n}_{W[k]}'] = v
    return o
if __name__ == '__main__':
    a, b, f = sys.argv[1:4]; J = [(d, h) for d in pd.date_range(a, b) for h in range(24, 49, 3)]
    with ThreadPoolExecutor(24) as x: r = [q for q in x.map(step, J) if q]
    pd.DataFrame(r).to_parquet(f); print(a, b, len(r), len(J), flush=True)
