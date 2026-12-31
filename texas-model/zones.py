"""ERCOT's hourly demand under each past weather year, summed over the eight zones, for delivery years 2026 and 2027."""
import pandas as pd, python_calamine as pc, numpy as np, warnings; warnings.filterwarnings('ignore')
from concurrent.futures import ProcessPoolExecutor
def one(z):
    it = pc.CalamineWorkbook.from_path(f'data/raw/{z}.xlsx').get_sheet_by_index(0).iter_rows(); h = [str(c).lower() for c in next(it)]; k = [i for i, c in enumerate(h) if c.startswith('pred_')]; j = [h.index(c) for c in ('year', 'month', 'day', 'hour')]; o = []   # column order and case differ between zones
    for r in it:
        if r[j[0]] in (2026, 2027): o.append([int(r[i]) for i in j] + [float(r[i]) if r[i] not in ('', None) else np.nan for i in k])
    return z, pd.DataFrame(o, columns=['y', 'm', 'd', 'h'] + [h[i][5:9] for i in k]).drop_duplicates(['y', 'm', 'd', 'h']).set_index(['y', 'm', 'd', 'h']).astype('f4')
if __name__ == '__main__':
    with ProcessPoolExecutor(4) as x: R = dict(x.map(one, ['FWest', 'Ncent', 'Coast', 'SCENT', 'South', 'East', 'North', 'West']))
    for z, d in R.items(): print(z, d.shape, list(d)[0], list(d)[-1], d.index[0], d.index[-1], round(float(d.max().median())), round(float(d.isna().mean().mean()), 3))
    s = sum(R.values()); s.to_parquet('data/loadwy.parquet'); print(s.shape, s.isna().mean().mean()); print(s.groupby('y').max().T.describe().round(0))
