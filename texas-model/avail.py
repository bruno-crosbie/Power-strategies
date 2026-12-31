"""Hourly plant that could run, by fuel, from the unit records: every status except out, emergency-only and unknown."""
import pandas as pd, numpy as np, glob
from concurrent.futures import ProcessPoolExecutor
from stack import G
NO = ['OUT', 'EMR', 'EMRSWGR', 'NA', '', 'ONHOLD']
def one(f):
    u = pd.read_parquet(f, columns=['q', 'rep', 'name', 'type', 'st', 'hsl', 'soc', 'socmax']); u = u[~u.rep].drop_duplicates(['q', 'name'], keep='last'); u['g'] = u.type.map(G); u['ok'] = ~u.st.fillna('').isin(NO); u['hsl'] = u.hsl.clip(lower=0)
    a = u[u.ok].groupby(['q', 'g']).hsl.sum().unstack(); a['soc'] = u[u.g == 'bat'].groupby('q').soc.sum(); a['socmax'] = u[u.g == 'bat'].groupby('q').socmax.sum(); return a
if __name__ == '__main__':
    with ProcessPoolExecutor(4) as x: d = pd.concat(x.map(one, sorted(glob.glob('data/sced/unit/*.parquet')), chunksize=16)).sort_index()
    d.index = d.index.floor('h'); d = d[~d.index.duplicated()]; d.to_parquet('data/avail.parquet'); print(d.shape, d.index[0], d.index[-1])
