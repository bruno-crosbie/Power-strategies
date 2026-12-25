"""Tests A, B and C in rules_v2.md."""
import pandas as pd,numpy as np,json,warnings,sys;warnings.filterwarnings('ignore')
import lightgbm as lgb,statsmodels.api as sm
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
R='/tmp/us/';P=pd.read_pickle(R+'prices.pkl');E=pd.read_parquet(R+'eia930.parquet');W=pd.read_parquet(R+'wx.parquet').dropna(subset=['t','ws','sr'])
hh=pd.read_excel(R+'hh.xls',sheet_name='Data 1',skiprows=2);hh.columns=['d','hh'];hh=hh.dropna().set_index('d').hh.asfreq('D').ffill()
HUB={'ERCOT':'North LMP','PJM':'Western Hub LMP','NYISO':'J - New York City LMP','ISONE':'Internal Hub LMP','MISO':'Indiana Hub LMP','SPP':'South Hub LMP','CAISO':'SP-15 LMP'}
M=list(HUB);LEN=np.array([7,5,5,5])
blk=lambda h:np.select([h<7,h<12,h<17,h<22],[0,1,2,3],-1)
def blocks(d):
    x=d.copy();x['b']=blk(x.index.get_level_values('h').values);x=x[x.b>=0]
    g=x.groupby([x.index.get_level_values('date'),'b']);v=g.mean();n=g.size();return v[n>=np.array([5,4,4,4])[v.index.get_level_values('b')]]
def nw(x,l=5):
    x=np.asarray(x,float);m=sm.OLS(x,np.ones(len(x))).fit(cov_type='HAC',cov_kwds={'maxlags':l});return float(m.params[0]),float(m.tvalues[0])
D=[]
for m in M:
    p=pd.DataFrame({'da':P[m]['da'][HUB[m]],'rt':P[m]['rt'][HUB[m]]}).dropna();e=E.loc[m].where(lambda z:z.abs()<3e5)
    e.loc[(e.demand<=0)|(e.dfc<=0)|((e.dfc/e.demand-1).abs()>.3),['demand','dfc']]=np.nan
    idx=pd.MultiIndex.from_product([pd.date_range('2020-10-01','2026-12-26'),range(4)],names=['date','b'])
    q=blocks(p).reindex(idx).join(blocks(e[['demand','dfc','gas','wind','solar']]).reindex(idx));q['m']=m
    q['dart']=q.da-q.rt;u=q.unstack('b')
    for c in('dart','rt','demand','wind','solar'):
        s=u[c];q[c+'_l2']=s.shift(2).stack().reindex(idx);q[c+'_m7']=s.shift(2).rolling(7,min_periods=4).mean().stack().reindex(idx)
        if c in('demand',):q[c+'_l7']=s.shift(7).stack().reindex(idx)
        if c in('dart','rt'):q[c+'_m28']=s.shift(2).rolling(28,min_periods=15).mean().stack().reindex(idx)
    q['derr_l2']=(u.demand-u.dfc).shift(2).stack().reindex(idx);q['mxd']=u.demand.max(axis=1).shift(2).rolling(365,min_periods=60).max().reindex(idx.get_level_values(0)).values
    D.append(q.reset_index())
D=pd.concat(D).merge(W,on=['m','date','b'],how='left')
D['dow']=D.date.dt.dayofweek;D['doy']=D.date.dt.dayofyear;D['mon']=D.date.dt.month
from pandas.tseries.holiday import USFederalHolidayCalendar
D['hol']=D.date.isin(USFederalHolidayCalendar().holidays('2020-01-01','2027-01-01')).astype(int)
D['hh']=(D.date-pd.Timedelta(days=3)).map(hh);D['mi']=D.m.map({k:i for i,k in enumerate(M)});D['wkend']=(D.dow>=5).astype(int)
D['trend']=(D.date-pd.Timestamp('2021-01-01')).dt.days
wx=['t','tx','tn','dp','hdd','cdd','ws','sr','dT','dW','tday']
Q=pd.date_range('2022-01-01','2026-10-01',freq='QS')
gb=lambda **k:lgb.LGBMRegressor(**{**dict(n_estimators=300,learning_rate=.04,num_leaves=24,min_child_samples=30,subsample=.8,subsample_freq=1,colsample_bytree=.8,reg_lambda=5,verbose=-1,n_jobs=4,random_state=1),**k})
def wf(tgt,F,mk,qs=Q,per=True,clip=None):
    out=pd.Series(np.nan,index=D.index);ok=D[tgt].notna()&D.t.notna()
    for t0 in qs:
        te0=(D.date>=t0)&(D.date<t0+pd.offsets.QuarterBegin(1,startingMonth=1))&D.t.notna();tr0=ok&(D.date<t0-pd.Timedelta(days=2))
        for m in(M if per else[None]):
            tr=tr0&(D.m==m) if m else tr0;te=te0&(D.m==m) if m else te0
            if tr.sum()<300 or te.sum()==0:continue
            y=D.loc[tr,tgt]
            if clip:y=y.clip(*y.quantile([clip,1-clip]))
            out[te]=mk().fit(D.loc[tr,F],y).predict(D.loc[te,F])
    return out
# ---- stage 1: relative targets keep level growth out of the trees
D['load_r']=D.demand-D.demand_m7;D['demand_l7r']=D.demand_l7-D.demand_m7;D['demand_l2r']=D.demand_l2-D.demand_m7
base=['b','dow','doy','hol']+wx
D['cap_w']=D.groupby(['m','b']).wind.transform(lambda s:s.shift(2).rolling(120,min_periods=20).quantile(.95));D['cap_s']=D.groupby(['m','b']).solar.transform(lambda s:s.shift(2).rolling(45,min_periods=10).quantile(.95))
D['wind_r']=(D.wind/D.cap_w).clip(0,2);D['solar_r']=np.where(D.cap_s>20,(D.solar/D.cap_s).clip(0,2),np.nan)
D['f_load']=wf('load_r',base+['demand_l2r','demand_l7r'],gb)+D.demand_m7
D['wind_l2r']=D.wind_l2/D.cap_w;D['solar_l2r']=D.solar_l2/D.cap_s
D['f_wind']=wf('wind_r',base+['wind_l2r'],gb)*D.cap_w
D['f_solar']=(wf('solar_r',base+['solar_l2r'],gb)*D.cap_s).where(D.cap_s>20,0)
D['err']=D.demand-D.dfc;D['gap']=D.f_load-D.dfc
D['f_err']=wf('err',base+['gap','derr_l2','demand_l2r'],lambda:gb(n_estimators=200,num_leaves=12,min_child_samples=60),clip=.01)
s1={}
for per,a,z in(('val','2022-07-01','2023-12-31'),('test','2024-01-01','2025-06-23'),('later','2025-06-24','2026-12-23')):
    d=D[(D.date>=a)&(D.date<=z)]
    for m in M:
        x=d[d.m==m].dropna(subset=['demand','dfc','f_load','wind','f_wind']);y=x.dropna(subset=['f_err','err'])
        s1[f'{per}|{m}']=dict(op_mape=float((x.err.abs()/x.demand).mean()*100),our_mape=float(((x.demand-x.f_load).abs()/x.demand).mean()*100),wind_r2=float(1-((x.wind-x.f_wind)**2).sum()/((x.wind-x.wind.mean())**2).sum()),wind_persist=float(1-((x.wind-x.wind_l2)**2).sum()/((x.wind-x.wind.mean())**2).sum()),err_r2=float(1-((y.err-y.f_err)**2).sum()/((y.err)**2).sum()),err_r2_vs_mean=float(1-((y.err-y.f_err)**2).sum()/((y.err-y.err.mean())**2).sum()),n=len(y))
print(pd.DataFrame(s1).T.round(3).to_string(),flush=True)
# ---- stage 2 (no operator forecast)
D['nl']=(D.f_load-D.f_wind-D.f_solar);D['nl_r']=D.nl/D.mxd;D['nl_m7']=(D.demand_m7-D.wind_m7-D.solar_m7)/D.mxd;D['nl_d']=D.nl_r-D.nl_m7;D['w_r']=D.f_wind/D.cap_w;D['w_d']=(D.f_wind-D.wind_m7)/D.mxd;D['s_d']=(D.f_solar-D.solar_m7)/D.mxd
D['nl2']=(D.nl_r-.6).clip(0)**2
for c in('dart_l2','dart_m7','dart_m28','rt_l2','rt_m7','rt_m28'):D[c+'c']=np.sign(D[c])*np.log1p(D[c].abs())
D['win']=D.mon.isin([12,1,2]).astype(int);D['sum']=D.mon.isin([6,7,8,9]).astype(int)
for k in range(4):D[f'b{k}']=(D.b==k).astype(int)
lin=['nl_r','nl2','nl_d','w_r','w_d','s_d','t','hdd','cdd','dT','dW','dart_l2c','dart_m7c','dart_m28c','rt_l2c','rt_m7c','rt_m28c','hh','wkend','win','sum','b0','b1','b2','b3']
tre=['mi','b','dow','mon']+lin[:18]
fm=D[lin].median()
D[lin]=D[lin].fillna(fm)
q2=pd.date_range('2022-07-01','2025-04-01',freq='QS')
D['A1']=wf('dart',lin,lambda:make_pipeline(StandardScaler(),Ridge(200)),q2,True,.01)
g2=lambda:gb(n_estimators=250,learning_rate=.03,num_leaves=10,min_child_samples=150,reg_lambda=20)
D['A2']=wf('dart',tre,g2,q2,False,.01)
D['pos']=np.where(D.dart.notna(),(D.dart>0).astype(float),np.nan)
D['A3']=2*wf('pos',tre,g2,q2,False)-1
D['A4']=(D.A1+D.A2)/2
def pnl(d,side,c,g='m'):
    x=d.assign(s=np.asarray(side,float));x['L']=LEN[x.b.astype(int)];x['p']=(x.s*x.dart-c*x.s.abs())*x.L;x['v']=x.s.abs()*x.L
    if x.v.sum()==0:return None,None
    day=x.groupby('date').p.sum();v=x.v.sum();h=x.groupby(g).p.sum();hv=x.groupby(g).v.sum()
    return dict(net=float(day.sum()/v),t=nw(day)[1],ex5=float((day.sum()-day.nlargest(5).sum())/v),worst=float(day.min()/v*len(day)/len(day)),total=float(day.sum()),mwh=float(v),hit=float((x.p[x.v>0]>0).mean()),by={k:float(h[k]/hv[k]) if hv[k] else None for k in h.index}),x
def per(a,z):return D[(D.date>=a)&(D.date<=z)].dropna(subset=['dart','A1','A2','A3'])
V=per('2022-07-01','2023-12-31');T=per('2024-01-01','2025-06-23')
res={'val':{},'test':{}}
for v,ths in(('A1',(1,2,4)),('A2',(1,2,4)),('A3',(.05,.1,.2)),('A4',(1,2,4))):
    for th in ths:
        res['val'][f'{v}|{th}']=pnl(V,np.where(V[v].abs()>th,np.sign(V[v]),0),1)[0]
print('\nA validation');[print(k,{a:(round(b,2) if not isinstance(b,dict) else {x:round(y,1) for x,y in b.items() if y is not None}) for a,b in r.items()}) for k,r in res['val'].items()]
best=max(res['val'],key=lambda k:res['val'][k]['t']);v,th=best.split('|');th=float(th)
r,xt=pnl(T,np.where(T[v].abs()>th,np.sign(T[v]),0),1);res['test'][best]=r;res['best']=best
print('A CHOSEN',best,'TEST',json.dumps(r))
# the side of the money: how much comes from always selling day-ahead on the same hours
print('A always-sell test',{k:round(z,2) for k,z in pnl(T,np.ones(len(T)),1)[0].items() if not isinstance(z,dict)})
print('A corr pred/actual test',{m:round(g[v].corr(g.dart,method='spearman'),3) for m,g in T.groupby('m')})
xv=pnl(V,np.where(V[v].abs()>th,np.sign(V[v]),0),1)[1]
pd.concat([xv,xt]).to_parquet(R+'A_trades.parquet')
# ---- C winter
c=[]
for m,g in D[D.b==0].groupby('m'):
    s=g.set_index('date').tday;cut=s.shift(1).expanding(300).quantile(.05);c.append(pd.DataFrame({'date':s.index,'m':m,'cold':(s<cut).values,'cut':cut.values}))
D=D.merge(pd.concat(c),on=['m','date'],how='left')
C=D[(D.date>='2021-11-01')&(D.date<='2025-06-23')].dropna(subset=['dart']);rc,xc=pnl(C,np.where(C.cold,-1,0),1);res['C']=rc
print('\nC',json.dumps(rc),'days',C[C.cold].groupby('m').date.nunique().to_dict());dd=xc[xc.v>0].groupby('date').p.sum();print('C cold-day only t',nw(dd),'n days',len(dd));print(dd.sort_values().head(4),dd.sort_values().tail(6))
res['C_days']=int(len(dd));xc[xc.v>0].to_parquet(R+'C_trades.parquet')
D.to_parquet(R+'D.parquet');json.dump(dict(stage1=s1,A=res),open(R+'resA.json','w'),default=float)
