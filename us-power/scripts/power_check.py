import pandas as pd,numpy as np,glob,json,warnings;warnings.filterwarnings('ignore')
import statsmodels.api as sm
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
R='/tmp/us/lmp/'
def rd(pat):
    o=[]
    for f in sorted(glob.glob(R+pat)):
        d=pd.read_csv(f,skiprows=3); d.columns=[c.strip() for c in d.columns]; o.append(d)
    d=pd.concat(o); d['date']=pd.to_datetime(d['Local Date']); d['h']=pd.to_datetime(d.iloc[:,1]).dt.hour
    return d
H={'ERCOT North':('ercot_lmp_da_hr_hubs_*','ercot_lmp_rt_15min_hubs_*','North LMP'),
'PJM West':('pjm_lmp_da_hr_hubs_*','pjm_lmp_rt_hr_hubs_*','Western Hub LMP'),
'New York City':('nyiso_lmp_da_hr_zones_*','nyiso_lmp_rt_hr_zones_*','J - New York City LMP'),
'New England':('isone_lmp_da_hr_hubs_*','isone_lmp_rt_hr_hubs_*','Internal Hub LMP'),
'MISO Indiana':('miso_lmp_da_hr_hubs_*','miso_lmp_rt_hr_hubs_*','Indiana Hub LMP')}
hr={}
for n,(a,b,c) in H.items():
    x=rd(a).groupby(['date','h'])[c].mean().rename('da'); y=rd(b).groupby(['date','h'])[c].mean().rename('rt')
    j=pd.concat([x,y],axis=1).dropna().loc['2020-10-17':'2025-06-23']; hr[n]=j
    print(n,len(j),'hours; expected',(pd.Timestamp('2025-06-23')-pd.Timestamp('2020-10-17')).days*24+24, j.da.mean().round(2),j.rt.mean().round(2), 'maxrt',j.rt.max())
pd.to_pickle(hr,'/tmp/us/hr.pkl')
def nw(x,l=5):
    x=np.asarray(x,float); m=sm.OLS(x,np.ones(len(x))).fit(cov_type='HAC',cov_kwds={'maxlags':l}); return m.params[0],m.tvalues[0]
blk=lambda h: np.select([h<7,h<12,h<17,h<22],[0,1,2,3],-1)
print('\nMEAN DART by hub/block/year ($/MWh)')
B={}
for n,j in hr.items():
    d=j.reset_index(); d['b']=blk(d.h); d=d[d.b>=0]; d['dart']=d.da-d.rt
    g=d.groupby(['date','b'])[['dart','rt','da']].mean().reset_index(); B[n]=g
    p=g.pivot(index='date',columns='b',values='dart')
    row=[f"{nw(p[k].dropna())[0]:.2f}({nw(p[k].dropna())[1]:.1f})" for k in range(4)]
    yr=d.groupby(d.date.dt.year).dart.mean().round(2).to_dict()
    print(n,'blocks',row,'years',yr,'median',p.median().round(2).tolist())
Hrs=[7,5,5,5]
# rules
out=[]
for n,g in B.items():
    for b in range(4):
        s=g[g.b==b].set_index('date').asfreq('D')
        f=pd.DataFrame({'l2':s.dart.shift(2),'l3':s.dart.shift(3),'m7':s.dart.shift(2).rolling(7,min_periods=5).mean(),'m28':s.dart.shift(2).rolling(28,min_periods=20).mean(),'m60':s.dart.shift(2).rolling(60,min_periods=40).mean(),'rt2':s.rt.shift(2),'rt7':s.rt.shift(2).rolling(7,min_periods=5).mean(),'dart':s.dart})
        f['hub']=n;f['b']=b;out.append(f.reset_index())
F=pd.concat(out).dropna(); F['mo']=F.date.dt.month;F['wd']=(F.date.dt.dayofweek>=5).astype(int)
F['r1']=1; F['r2']=np.sign(F.m60); F['pred']=np.nan
X=pd.concat([F[['l2','l3','m7','m28','m60','rt2','rt7','wd']].clip(-500,500),pd.get_dummies(F.b,prefix='b').astype(float),pd.get_dummies(F.mo,prefix='m').astype(float)],axis=1)
F=F.reset_index(drop=True);X=X.reset_index(drop=True)
for n in H:
    m=(F.hub==n)
    for t0 in pd.date_range('2022-01-01','2025-06-01',freq='MS'):
        tr=m&(F.date<t0-pd.Timedelta(days=2)); te=m&(F.date>=t0)&(F.date<t0+pd.offsets.MonthBegin(1))
        if te.sum()==0: continue
        y=F.dart[tr];lo,hi=y.quantile([.01,.99]); M=make_pipeline(StandardScaler(),Ridge(100)).fit(X[tr],y.clip(lo,hi)); F.loc[te,'pred']=M.predict(X[te])
F['w']=F.b.map(dict(enumerate(Hrs)))
def score(d,side,c):
    q=d.copy();q['s']=side; q['pnl']=(q.s*q.dart-c*q.s.abs())*q.w; q['mwh']=q.s.abs()*q.w
    day=q.groupby('date').pnl.sum(); tot=day.sum(); mw=q.mwh.sum()
    perhub={h:round(v.pnl.sum()/max(v.mwh.sum(),1),2) for h,v in q.groupby('hub')}
    return dict(per_mwh=round(tot/mw,2),t=round(nw(day)[1],2),ex5=round((tot-day.nlargest(5).sum())/mw,2),worst5=round(day.nsmallest(5).sum()/mw,2),hubs=perhub,mwh=int(mw))
P=F.dropna(subset=['pred'])
res={}
for nm,a,z in [('dev 2022-23','2022-01-01','2023-12-31'),('TEST 2024-Jun25','2024-01-01','2025-06-23')]:
    d=P[(P.date>=a)&(P.date<=z)]
    for c in (0,1,2):
        for r in ('r1','r2','r3'):
            side=d[r] if r!='r3' else np.where(d.pred.abs()>c,np.sign(d.pred),0)
            k=score(d,side,c); res[f'{nm}|{r}|cost{c}']=k; print(nm,r,'cost',c,k)
json.dump({k:{a:(float(b) if not isinstance(b,dict) else {x:float(z) for x,z in b.items()}) for a,b in v.items()} for k,v in res.items()},open('/tmp/us/rule_results.json','w'),indent=1)
