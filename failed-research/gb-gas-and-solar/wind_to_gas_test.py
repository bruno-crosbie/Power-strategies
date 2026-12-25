import pandas as pd,numpy as np
P='/mnt/project-files/remit/data/'
L='Europe/London'
def gd(t): # gas day label, 05:00 London start
    x=t.dt.tz_convert(L).dt.tz_localize(None)-pd.Timedelta(hours=5); return x.dt.normalize(),x.dt.hour
f=pd.read_parquet('fuel.parquet');f['t']=pd.to_datetime(f.startTime,utc=True)
f=f.drop_duplicates(['t','fuelType'],keep='last').pivot(index='t',columns='fuelType',values='generation')
w=pd.read_parquet(P+'forecasts/windfor.parquet');w['t']=pd.to_datetime(w.startTime,utc=True);w['p']=pd.to_datetime(w.publishTime,utc=True)
w['g'],w['h']=gd(w.t)
# last forecast published before 12:00 London the day before the gas day
cut=(w.g-pd.Timedelta(hours=12)).dt.tz_localize(L).dt.tz_convert('UTC')
v=w[w.p<=cut].sort_values('p').drop_duplicates('t',keep='last').set_index('t').generation.rename('wf')
h=f.resample('1h').mean().join(v,how='inner').dropna();h=h.reset_index();h['g'],h['h']=gd(h.t)
h['err']=h.WIND-h.wf
d=h.groupby('g').agg(n=('t','size'),wind=('WIND','mean'),wf=('wf','mean'),ccgt=('CCGT','mean'),err=('err','mean'))
am=h[h.h<7].groupby('g').agg(eam=('err','mean'),cam=('CCGT','mean'));pm=h[h.h>=9].groupby('g').agg(epm=('err','mean'),cpm=('CCGT','mean'))
d=d.join(am).join(pm);d=d[d.n>=23]
s=pd.read_excel('ons/systemaveragepriceofgasdataset171226.xlsx',sheet_name='1.Daily SAP Gas',header=4).iloc[:,:2];s.columns=['g','sap'];s['g']=pd.to_datetime(s.g,errors='coerce');s=s.dropna().set_index('g').sap.astype(float)
r=np.log(s).diff();d['r']=r;d['r1']=r.shift(-1);d['sap']=s;d['sap_1']=s.shift(1)
mid=pd.read_parquet(P+'hh_features.parquet')[['t','mid']];mid['g'],_=gd(mid.t);d['mid']=mid.groupby('g').mid.mean()
d['we']=d.index.dayofweek>=5
def ols(y,X,t):
    X=np.column_stack([np.ones(len(X)),X]);b=np.linalg.lstsq(X,y,rcond=None)[0];e=y-X@b
    XtX=np.linalg.inv(X.T@X);S=(X*e[:,None]);M=S.T@S
    for l in range(1,6): G=S[l:].T@S[:-l];M+=(1-l/6)*(G+G.T)
    se=np.sqrt(np.diag(XtX@M@XtX));print(t,'n',len(y),'b',b[1:].round(5),'t',(b/se)[1:].round(2),'R2',round(1-e.var()/y.var(),3))
print(d.index.min(),d.index.max(),len(d));print('wind err GW mean/sd/mae',(d.err/1e3).agg(['mean','std']).round(2).tolist(),round(d.err.abs().mean()/1e3,2))
for nm,q in [('all',d),('2022-24',d[:'2024']),('2025-26',d['2025':])]:
    q=q.dropna();print('==',nm)
    dd=q.copy();ch=dd[['ccgt','wf','err']].diff().dropna()
    ols(ch.ccgt.values,ch[['wf','err']].values,'dCCGT ~ dfcst,derr')
    ols(q.epm.values,q[['eam']].values,'pm err ~ am err')
    print('corr r,err',q.r.corr(q.err).round(3),'spearman',q.r.rank().corr(q.err.rank()).round(3))
    ols(q.r.values*100,np.column_stack([q.err/1e3,q.wf.diff().fillna(0)/1e3,q.we]),'SAP ret% ~ err GW, dfcst GW, weekend')
    ols(q.r1.values*100,np.column_stack([q.err/1e3]),'NEXT-day SAP ret% ~ err GW')
    ols(q.r1.values*100,np.column_stack([q.eam/1e3]),'NEXT-day SAP ret% ~ morning err GW')
    ols(q.r.values*100,np.column_stack([q.eam/1e3]),'same-day SAP ret% ~ morning err GW')
    lo,hi=q.err.quantile([.1,.9]);print('mean SAP ret% low-wind-surprise decile',(q.r[q.err<=lo].mean()*100).round(2),'high',(q.r[q.err>=hi].mean()*100).round(2))
    # power vs gas
    q=q.assign(sp=q.mid-q.sap*10/0.49);print('MID/SAP corr',q.mid.corr(q.sap).round(2),'spark spread mean/sd',q.sp.mean().round(1),q.sp.std().round(1))
    lq=q[q.wind<q.wind.quantile(.33)];hq=q[q.wind>q.wind.quantile(.67)];print('MID-SAP corr low wind',lq.mid.corr(lq.sap).round(2),'high wind',hq.mid.corr(hq.sap).round(2), 'spark low/high wind',lq.sp.mean().round(1),hq.sp.mean().round(1))
d.to_parquet('daily.parquet')
