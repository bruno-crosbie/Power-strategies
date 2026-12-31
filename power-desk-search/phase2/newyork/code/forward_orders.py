"""Orders of the forward test (V2) for one delivery day.  python3 forward_orders.py YYYY-MM-DD DATA_DIR 
Prints and writes orders_YYYYMMDD.csv: zone, hour beginning, whole MW, + virtual supply, - virtual load, price-taking. Exits without orders if a needed file is missing."""
import os,sys; H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.join(H,'..')); import numpy as np,pandas as pd,engine as E
def orders(day,d):
    day=pd.Timestamp(day); D=day.normalize(); dart,da,lf=E.S.load(d,D); da=da.copy(); n=len(dart); t=dart.index
    raw=lambda k,x:E.S._read(d,k,D).query('d==@x')
    need=[('day-ahead prices for D-1',len(raw('damlbmp',D-pd.Timedelta('1D')))>=11*23),('real-time prices for D-2',len(raw('rtlbmp',D-pd.Timedelta('2D')))>=11*23),('real-time prices for D-1, hours 0-3',raw('rtlbmp',D-pd.Timedelta('1D')).query('h<4').h.nunique()==4)]
    f=E.S._read(d,'isolf',D); need.append(('load forecast file D-1',bool(((f.d==D)&(pd.to_datetime(f.file)==D-pd.Timedelta('1D'))).any())))
    v=dart.to_numpy().copy(); v[n-1]=0; m=v[n-2].reshape(11,24); m[:,4:]=0; dart=pd.DataFrame(v,index=t,columns=dart.columns); da[n-1]=da[n-2]      # nothing after 04:00 on D-1 is used
    miss=[a for a,ok in need if not ok]
    if miss: return None,miss
    Q=np.load(os.path.join(H,'qslope_zone_hour.npy')); key=(t.month.to_numpy()%12//3)*2+(t.dayofweek>=5).astype(int); q=Q[key].reshape(n,-1)
    return E.run({'v2':dict(q=2*q,hurdle=2.0)},D,D,dart,da,lf)['v2'],[]
if __name__=='__main__':
    w,miss=orders(sys.argv[1],sys.argv[2])
    if w is None: sys.exit('NO ORDERS, missing: '+'; '.join(miss))
    s=w.iloc[0]; s=s[s!=0].astype(int).rename('mw').reset_index(); s.columns=['zone','hour','mw']; s.to_csv(f'orders_{pd.Timestamp(sys.argv[1]):%Y%m%d}.csv',index=False); print(s.to_string(index=False)[:1500]); print('MWh',s.mw.abs().sum(),'net by hour, largest',s.groupby('hour').mw.sum().abs().max())
