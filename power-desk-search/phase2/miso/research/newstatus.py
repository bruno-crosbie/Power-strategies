# status file for 2016-2026: search-year flags, then MISO's reports for 2025-26. No profit is computed.
import numpy as np,pandas as pd
O='/home/user/desk/phase2/miso/'; z=np.load(O+'dd/status.npz'); r=pd.read_parquet('/home/user/desk/audit/deadrep_all.parquet'); D0=pd.DatetimeIndex(z['dates']); D=pd.date_range(D0[0],'2026-12-31'); n0=z['nodes'].astype(str); nd=np.array(sorted(set(n0)|set(r.node.astype(str)))); hb=np.array([0]*6+[1]*5+[2]*6+[3]*6+[0]); H=np.array([7,5,6,6.])
X=np.zeros((len(D),len(nd),4),'float32'); d=r.t.dt.normalize(); np.add.at(X,(D.get_indexer(d),np.searchsorted(nd,r.node.astype(str)),hb[r.t.dt.hour.values]),1); X=np.minimum(X/H,1); flag=X.mean(2)>=.5; fill=1-X; k=len(D0); j=np.searchsorted(nd,n0)
flag[:k]=False; fill[:k]=1; flag[np.ix_(np.arange(k),j)]=z['flag']; fill[np.ix_(np.arange(k),j)]=z['fill']; en=np.full((len(D),4),np.nan,'float32'); en[:k]=z['energy']; np.savez_compressed(O+'ddnew/status.npz',dates=D.values,nodes=nd,flag=flag,fill=fill.astype('float32'),energy=en)
print('report days 2025-26',d.nunique(),'dead nodes a day',round(float(flag[k:k+715].sum(1).mean()),1))
