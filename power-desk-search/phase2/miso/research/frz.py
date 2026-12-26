# frozen module on the search years, results kept for study
import sys,time; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/miso'); import strategy as S,numpy as np,pandas as pd,desk
t0=time.time(); O='/home/user/desk/phase2/miso/'; P=S.load(O+'dd','2024-12-31'); print('load',round(time.time()-t0),P.sp.shape,len(P.keys),flush=True)
W,i=S.books(P,'2018-01-01','2024-12-31'); print('books',round(time.time()-t0),flush=True); np.savez_compressed(O+'w/frz.npz',W=W,i=i,nodes=P.nodes,dates=P.dates.values)
f=pd.DataFrame(P.sf_fit,columns=['t','da','y','e']); f['yr']=P.dates[f.t].year; print(f.groupby(['yr','da'])[['y','e']].sum().assign(r2=lambda d:1-d.e/d.y).r2.unstack().round(3).to_string())
d=S.settle(P,W,i); d.to_parquet(O+'w/frz_daily.parquet')
for a,b in(('2018','2021'),('2022','2024')): print(a,b,desk.score(d.loc[a:b]))
