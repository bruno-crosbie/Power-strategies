"""Block features per market from the GFS 06z D-1 run. Blocks: 0-7, 7-12, 12-17, 17-22 local."""
import numpy as np,pandas as pd,glob
LAT=np.arange(50,23,-1);LON=np.arange(-126,-65)
C={'ERCOT':[(32.8,-97,3),(29.8,-95.4,3),(29.5,-98.5,1.5),(30.3,-97.7,1),(31.9,-102,.7),(26.2,-98.2,.6)],
'PJM':[(40,-75.2,3),(39.3,-76.6,1.5),(38.9,-77,2.2),(41.9,-87.7,3),(40.4,-80,1),(40,-83,1.5),(41.5,-81.7,1.5),(36.9,-76.2,1),(40.7,-74.2,2.5)],
'NYISO':[(40.7,-74,8),(42.9,-78.9,1),(42.7,-73.8,1),(40.8,-73,2)],'ISONE':[(42.4,-71.1,4),(41.8,-72.7,2),(43.7,-70.3,1),(41.8,-71.4,1)],
'MISO':[(45,-93.3,2),(43,-87.9,1.5),(42.3,-83.1,2.5),(39.8,-86.2,1.5),(38.6,-90.2,1.5),(41.6,-93.6,1),(30,-90.1,1.5),(34.7,-92.3,1)],
'SPP':[(35.5,-97.5,2),(39.1,-94.6,2),(37.7,-97.3,1),(41.3,-96,1),(36.2,-96,1)],'CAISO':[(34.05,-118.2,4),(37.8,-122.2,2),(32.8,-117,1.5),(38.6,-121.5,1),(33.9,-117.3,1.5),(36.7,-119.8,1)]}
W={'ERCOT':[(32.4,-100.5),(34.5,-101.5),(31.5,-101.5),(27.5,-97.8),(33.8,-99.5)],'PJM':[(40.5,-88.5),(41,-86.8),(40.2,-79),(41.2,-84.5)],
'NYISO':[(42.6,-78.4),(44,-75.5)],'ISONE':[(45,-70),(41.2,-70.8)],'MISO':[(43.2,-95.5),(42,-94),(44.2,-96),(47,-99),(43.5,-84)],
'SPP':[(36.5,-99),(38,-99.5),(41.5,-98.5),(35.5,-98.5),(46.5,-101),(34.8,-103)],'CAISO':[(35,-118.4),(37.7,-121.6),(33.9,-116.6)]}
S={'ERCOT':[(31.3,-102.8),(32,-100.5),(29.5,-98),(31.5,-96.5)],'PJM':[(37,-77.5),(39.5,-75.3),(40.2,-83.5)],'NYISO':[(42.7,-74.5)],'ISONE':[(42.2,-72)],'MISO':[(39.5,-87),(33.5,-91),(43,-89.5)],'SPP':[(35,-99),(37.5,-98)],'CAISO':[(35.3,-119),(33.5,-115.5),(35,-117.3),(36.5,-120.2)]}
TZ={'ERCOT':6,'PJM':5,'NYISO':5,'ISONE':5,'MISO':5,'SPP':6,'CAISO':8}
def pt(a,la,lo):  # bilinear over last two axes
    y=50-la;x=lo+126;i=min(int(y),25);j=min(int(x),59);u,v=y-i,x-j
    return a[...,i,j]*(1-u)*(1-v)+a[...,i+1,j]*u*(1-v)+a[...,i,j+1]*(1-u)*v+a[...,i+1,j+1]*u*v
R0=np.array([24,27,30,33,36,39,42,45,48,51]);R1=np.array([48,54,60,66,72])
def one(f):
    rows=[]
    if 1:
        z=np.load(f);days=pd.to_datetime(z['days'])
        t=z['t']-273.15;d=z['d']-273.15;s=z['s'];w=np.hypot(z['u'],z['v']);rt=z['rt']-273.15;rw=np.hypot(z['ru'],z['rv'])
        # previous run's view of the same delivery day comes from row i-1
        for m in C:
            wt=np.array([c[2] for c in C[m]]);wt=wt/wt.sum()
            g=lambda a,P,we=None:np.average(np.stack([pt(a,*p[:2]) for p in P],-1),axis=-1,weights=we)
            T=g(t,C[m],wt);D=g(d,C[m],wt);SO=g(s,S[m]);HD=g(np.maximum(18-t,0),C[m],wt);CD=g(np.maximum(t-20,0),C[m],wt)
            # power curve proxy
            pc=lambda v:np.clip((v-3)/9,0,1)**2*(3-2*np.clip((v-3)/9,0,1))
            WS=np.mean(np.stack([pc(pt(w,*p)) for p in W[m]],-1),-1);WR=np.mean(np.stack([pc(pt(rw,*p)) for p in W[m]],-1),-1);TR=g(rt,C[m],wt)
            tz=TZ[m]; dst=np.array([1 if (x+pd.Timedelta(days=1)).tz_localize('America/New_York',ambiguous=True).dst().seconds else 0 for x in days])
            for b,(a,e) in enumerate([(0,7),(7,12),(12,17),(17,22)]):
                for i,x in enumerate(days):
                    off=tz-dst[i] if m!='MISO' else 5
                    lo,hi=18+off+a,18+off+e   # 06z run on D-1 -> local midnight of D is f(18+off)
                    q=np.linspace(lo,hi,6)
                    ip=lambda v:np.interp(q,R0,v[i])
                    # radiation comes as 6 h means; assign step value to the window before it
                    six=[(24,18),(30,24),(36,30),(42,36),(48,42)]
                    sv=np.mean([next((SO[i,list(R0).index(u)] for u,l in six if l<h<=u),0.) for h in q])
                    lq=q+24;r=lambda v:np.interp(lq,R1,v[i-1]) if i>0 else np.full(6,np.nan)
                    rows.append((m,x+pd.Timedelta(days=1),b,ip(T).mean(),ip(T).max(),ip(T).min(),ip(D).mean(),ip(HD).mean(),ip(CD).mean(),ip(WS).mean(),sv,ip(T).mean()-r(TR).mean(),ip(WS).mean()-r(WR).mean(),T[i].mean()))
    return rows
def build():
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as x: rows=sum(x.map(one,sorted(glob.glob('/tmp/us/gfs/*.npz'))),[])
    X=pd.DataFrame(rows,columns=['m','date','b','t','tx','tn','dp','hdd','cdd','ws','sr','dT','dW','tday'])
    return X
if __name__=='__main__':
    X=build();X.to_parquet('/tmp/us/wx.parquet');print(X.shape,X.isna().mean().round(3).to_dict());print(X[X.b==2].groupby('m')[['t','ws','sr','dT','dW']].mean().round(2))
