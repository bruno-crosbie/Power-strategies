"""Test B (congestion paths) and D (battery) in rules_v2.md."""
import pandas as pd,numpy as np,json,warnings;warnings.filterwarnings('ignore')
import statsmodels.api as sm
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
R='/tmp/us/';P=pd.read_pickle(R+'prices.pkl');D0=pd.read_parquet(R+'D.parquet')
blk=lambda h:np.select([h<7,h<12,h<17,h<22],[0,1,2,3],-1);LEN=np.array([7,5,5,5])
def nw(x,l=5):
    x=np.asarray(x,float);m=sm.OLS(x,np.ones(len(x))).fit(cov_type='HAC',cov_kwds={'maxlags':l});return float(m.params[0]),float(m.tvalues[0])
A='American Electric Power Co., Inc - Dayton LMP'
PT=[('ERCOT','West LMP','North LMP'),('ERCOT','West LMP','Houston LMP'),('ERCOT','South LMP','North LMP'),('ERCOT','North LMP','Houston LMP'),
('PJM','North Illinois Hub LMP','Western Hub LMP'),('PJM',A,'Western Hub LMP'),('PJM','Western Hub LMP','Dominion Hub LMP'),('PJM','Western Hub LMP','Eastern Hub LMP'),('PJM','Western Hub LMP','New Jersey Hub LMP'),
('NYISO','A - West LMP','C - Central LMP'),('NYISO','C - Central LMP','J - New York City LMP'),('NYISO','C - Central LMP','K - Long Island LMP'),
('MISO','Minnesota Hub LMP','Indiana Hub LMP'),('MISO','Indiana Hub LMP','Michigan Hub LMP'),('MISO','Arkansas Hub LMP','Indiana Hub LMP'),
('SPP','North Hub LMP','South Hub LMP'),('CAISO','NP-15 LMP','SP-15 LMP')]
o=[]
for m,a,z in PT:
    j=P[m].dropna(subset=[('da',a),('da',z),('rt',a),('rt',z)]);x=pd.DataFrame({'das':j['da'][z]-j['da'][a],'rts':j['rt'][z]-j['rt'][a]});x['b']=blk(x.index.get_level_values('h').values);x=x[x.b>=0]
    g=x.groupby([x.index.get_level_values('date'),'b']).mean();idx=pd.MultiIndex.from_product([pd.date_range('2020-10-17','2025-06-23'),range(4)],names=['date','b']);g=g.reindex(idx);g['pay']=g.rts-g.das;u=g.unstack('b')
    for w in(60,120):
        s=u.pay.shift(2);mu=s.rolling(w,min_periods=w//2).mean();g[f'mu{w}']=mu.stack().reindex(idx);g[f't{w}']=(mu/(s.rolling(w,min_periods=w//2).std()/np.sqrt(s.rolling(w,min_periods=w//2).count()))).stack().reindex(idx)
    for c in('pay','das','rts'):g[c+'_l2']=u[c].shift(2).stack().reindex(idx);g[c+'_m7']=u[c].shift(2).rolling(7,min_periods=4).mean().stack().reindex(idx);g[c+'_m28']=u[c].shift(2).rolling(28,min_periods=15).mean().stack().reindex(idx)
    sh=lambda s:s.replace(' Hub LMP','').replace(' LMP','').replace('American Electric Power Co., Inc - Dayton','AEP-Dayton').split(' - ')[-1]
    g['m']=m;g['path']=f'{m}: {sh(a)} to {sh(z)}';g['cost']=1. if m in('ERCOT','PJM') else 2.;o.append(g.reset_index())
G=pd.concat(o).merge(D0[['m','date','b','nl_r','nl_d','w_r','w_d','s_d','ws','sr','t','hdd','cdd','dW','dT','hh','wkend','win','sum','f_wind','f_solar']],on=['m','date','b'],how='left')
F=['nl_r','nl_d','w_r','w_d','s_d','ws','sr','t','hdd','cdd','dW','dT','hh','wkend','win','sum']+[c+s for c in('pay','das','rts') for s in('_l2','_m7','_m28')]
for k in range(4):G[f'b{k}']=(G.b==k)*1.;G[f'w{k}']=G[f'b{k}']*G.w_r.fillna(0)
F+=[f'b{k}' for k in range(4)]+[f'w{k}' for k in range(4)]
for c in[c for c in F if c[:3] in('pay','das','rts')]:G[c]=np.sign(G[c])*np.log1p(G[c].abs())
X=G[F].astype(float);X=X.fillna(X.median());G['B2']=np.nan
for p in G.path.unique():
    for t0 in pd.date_range('2022-07-01','2025-04-01',freq='QS'):
        tr=(G.path==p)&(G.date<t0-pd.Timedelta(days=2))&G.pay.notna()&(G.date>='2021-01-03');te=(G.path==p)&(G.date>=t0)&(G.date<t0+pd.offsets.QuarterBegin(1,startingMonth=1))
        if tr.sum()<300:continue
        y=G.pay[tr];y=y.clip(*y.quantile([.01,.99]));G.loc[te,'B2']=make_pipeline(StandardScaler(),Ridge(200)).fit(X[tr],y).predict(X[te])
def pnl(d,s):
    x=d.assign(s=np.asarray(s,float));x['L']=LEN[x.b.astype(int)];x['p']=(x.s*x.pay-x.cost*x.s.abs())*x.L;x['v']=x.s.abs()*x.L
    if x.v.sum()==0:return None,x
    day=x.groupby('date').p.sum();v=x.v.sum();h=x.groupby('path').p.sum();hv=x.groupby('path').v.sum();mk=x.groupby('m').p.sum();mv=x.groupby('m').v.sum()
    return dict(net=float(day.sum()/v),t=nw(day)[1],ex5=float((day.sum()-day.nlargest(5).sum())/v),total=float(day.sum()),mwh=float(v),hit=float((x.p[x.v>0]>0).mean()),by={k:(float(h[k]/hv[k]) if hv[k] else None) for k in h.index},mk={k:(float(mk[k]/mv[k]) if mv[k] else None) for k in mk.index}),x
per=lambda a,z:G[(G.date>=a)&(G.date<=z)].dropna(subset=['pay','B2'])
V=per('2022-07-01','2023-12-31');T=per('2024-01-01','2025-06-23')
S={f'B1|{w}|{k}':(lambda d,w=w,k=k:np.where(d[f't{w}'].abs()>k,np.sign(d[f'mu{w}']),0)) for w in(60,120) for k in(1,2)};S|={f'B2|{h}':(lambda d,h=h:np.where(d.B2.abs()>h,np.sign(d.B2),0)) for h in(1,2,4)}
val={k:pnl(V,f(V))[0] for k,f in S.items()}
for k,r in val.items():print(k,r and {a:round(b,2) for a,b in r.items() if not isinstance(b,dict)})
best=max((k for k in val if val[k]),key=lambda k:val[k]['t']);r,xt=pnl(T,S[best](T));xv=pnl(V,S[best](V))[1];pd.concat([xv,xt]).to_parquet(R+'B_trades.parquet')
print('B CHOSEN',best,json.dumps(r))
desc=G.dropna(subset=['pay']).groupby('path').agg(da=('das','mean'),rt=('rts','mean'),pay=('pay','mean')).round(2);print(desc.to_string())
# monthly day-ahead value of each path (what a congestion contract pays)
mon=G.assign(L=LEN[G.b]).dropna(subset=['das']).assign(v=lambda d:d.das*d.L).groupby(['path',G.date.dt.to_period('M')]).agg(v=('v','sum'),L=('L','sum'));mon=(mon.v/mon.L).unstack(0)
corr={p:float(mon[p].corr(mon[p].shift(12))) for p in mon};c1={p:float(mon[p].corr(mon[p].shift(1))) for p in mon};print('same-month-last-year corr',{k:round(v,2) for k,v in corr.items()});print('last month corr median',np.median(list(c1.values())))
G.to_parquet(R+'G.parquet')
# ---- D battery
hub={'ERCOT':'North LMP','PJM':'Western Hub LMP','NYISO':'J - New York City LMP','ISONE':'Internal Hub LMP','MISO':'Indiana Hub LMP','SPP':'South Hub LMP','CAISO':'SP-15 LMP'}
eff=.86;B=[]
def sched(sh):  # best 2 charge hours before best 2 discharge hours
    be=(-1e9,None);n=24
    cs=np.array([sh[i]+sh[i+1] for i in range(23)])
    mn=np.inf;mi=0
    for d in range(2,23):
        if cs[d-2]<mn:mn=cs[d-2];mi=d-2
        v=cs[d]*eff-mn
        if v>be[0]:be=(v,(mi,d))
    return be[1]
for m,h in hub.items():
    u=P[m]['da'][h].unstack('h').reindex(pd.date_range('2020-10-17','2025-06-23'));mu=u.shift(2).rolling(7,min_periods=4).mean()
    for d in u.index:
        a=u.loc[d].values;s=mu.loc[d].values
        if np.isnan(a).any() or np.isnan(s).any():continue
        vv=lambda q:(a[q[1]]+a[q[1]+1])*eff-(a[q[0]]+a[q[0]+1]);k=sched(s);B.append((m,d,vv(k),max(0,vv(sched(a))),k[0],k[1]))
B=pd.DataFrame(B,columns=['m','date','rule','best','c','d']);B.to_parquet(R+'battery.parquet')
y=B.assign(y=B.date.dt.year).groupby(['m','y'])[['rule','best']].mean().round(1).unstack();print('battery $/MW-day\n',y.to_string());print('capture',(B.rule.sum()/B.best.sum()).round(3));print(B.assign(q=B.date.dt.to_period('Q')).query("m=='ERCOT'").groupby('q').rule.mean().round(0).to_dict())
json.dump(dict(val=val,best=best,test=r,corr12=corr,corr1=c1,desc=desc.to_dict('index')),open(R+'resB.json','w'),default=float)
