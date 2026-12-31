"""Hourly MERRA-2 (temperature, dew point, 50 m wind) and SYN1deg/MERRA-2 (sun) at 12 Texas points from the NASA POWER archive on AWS."""
import xarray as xr, pandas as pd, sys, time
from gfs import P
B = 'https://nasa-power.s3.us-west-2.amazonaws.com/'
D = {k: xr.open_zarr(f'{B}{k}/temporal/power_{k}_hourly_temporal_utc.zarr', consolidated=True) for k in ('merra2', 'syn1deg')}
if len(sys.argv) < 2:
    for k, d in D.items(): print(k, dict(d.sizes), str(d.time.values[0]), str(d.time.values[-1]), [v for v in d.data_vars][:80]); 

else:
    o = {}
    la, lo = xr.DataArray([p[0] for p in P.values()], dims='p'), xr.DataArray([p[1] for p in P.values()], dims='p')
    import dask; dask.config.set(scheduler='threads', num_workers=24)
    m, s = D['merra2'], D['syn1deg']
    q = xr.Dataset({k: m[k].sel(lat=la, lon=lo, method='nearest').drop_vars(['lat', 'lon']) for k in ('T2M', 'T2MDEW', 'WS50M')})
    q2 = s[['ALLSKY_SFC_SW_DWN', 'CLRSKY_SFC_SW_DWN']].sel(lat=la, lon=lo, method='nearest').drop_vars(['lat', 'lon'])
    a, b = dask.compute(q, q2); N = list(P)
    f = pd.concat([pd.DataFrame(x[k].values, index=x.time.values, columns=[f'{n}_{c}' for n in N]) for x, k, c in ((a,'T2M','t'),(a,'T2MDEW','td'),(a,'WS50M','w'),(b,'ALLSKY_SFC_SW_DWN','s'),(b,'CLRSKY_SFC_SW_DWN','cs'))], axis=1).astype('float32')
    f = f.where(f > -900).dropna(how='all'); f.to_parquet('data/power.parquet'); print(f.shape, f.index[[0, -1]], f.isna().mean().groupby(lambda c: c.split('_')[1]).mean()); print({c: str(f[f'dallas_{c}'].last_valid_index()) for c in ('t','w','s')})
