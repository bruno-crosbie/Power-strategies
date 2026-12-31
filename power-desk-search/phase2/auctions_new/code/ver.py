"""Family P versions on the panel. usage: ver.py panel first last ; appends to trials.csv"""
import sys; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/auctions_new')
import transfer as T, numpy as np, pandas as pd, os, csv
desk=T.desk; TR='/home/user/power-strategies/power-desk-search/phase2/auctions_new/trials.csv'
def prep(f):
    d=pd.read_parquet(f).reset_index(drop=True); d=d[d.r30.notna()]; d['ref']=d.r1.fillna(d['last']); d['lost']=d.pay.isna(); d['pay']=d.pay.fillna(0); d['ann']=d.ann.fillna(d['last']); d['ly']=d.ly.fillna(d.p12)
    d['e']=d.pay-d.px; d['cost0']=1/d.h+.1*d.ref.abs()+.02; d['P']=pd.PeriodIndex(d.m,freq='M'); return d.reset_index(drop=True)
FE=['ref','last','ann','r30','p12','p3','ly','s12','win']
def design(d):
    X=np.column_stack([np.sign(d[c])*np.log1p(d[c].abs()) if c!='win' else d[c] for c in FE]+[(d.r30-d.ref).clip(-3,3),(d.p12-d.ref).clip(-3,3),(d.ly-d.ref).clip(-3,3),(d.ref-d['last']).clip(-3,3),np.log(d.nh),np.log1p(d.mw),d.ref.abs().clip(0,10)]); return np.nan_to_num(X)
def walk(d,kind='ridge',minm=18):
    """prediction of pay - px with months to M-2 only"""
    X=design(d); y=d.e.clip(-5,5).values; w=np.sqrt(d.mw.values)/(1+d.ref.abs().values); p=np.full(len(d),np.nan); o=d.P.values; ms=sorted(set(o)); ok=np.isfinite(d.px.values)
    for i,M in enumerate(ms):
        tr=(d.P<=M-2).values&ok; te=(d.P==M).values
        if len(set(o[tr]))<minm: continue
        mu,sd=X[tr].mean(0),X[tr].std(0)+1e-9; Z=(X[tr]-mu)/sd; Zt=(X[te]-mu)/sd
        if kind=='ridge': A=(Z*w[tr,None]).T@Z; a0=np.average(y[tr],weights=w[tr]); b=np.linalg.solve(A+.02*w[tr].sum()*np.eye(Z.shape[1]),(Z*w[tr,None]).T@(y[tr]-a0)); p[te]=a0+Zt@b
        else:
            from lightgbm import LGBMRegressor
            if i%3==0 or 'g' not in dir(walk): walk.g=LGBMRegressor(n_estimators=150,num_leaves=15,learning_rate=.04,min_child_samples=2000,subsample=.7,subsample_freq=1,colsample_bytree=.7,n_jobs=2,verbose=-1,random_state=0).fit(X[tr],y[tr],sample_weight=w[tr])
            p[te]=walk.g.predict(X[te])
    return p
def book(d,D,sel,score,top=60,risk=5000.,cap=25.,room=.25,clust=True):
    x=d[sel].assign(score=score[sel]); out=[]
    for (m,c),g in x.groupby(['m','cls']):
        g=g.sort_values('score',ascending=False).head(max(6*top,300))
        if clust: g=T._fast(D,pd.Period(m,'M'),c,g,g.score.values)
        out.append(g.head(top))
    o=pd.concat(out); o['q']=np.minimum(cap,risk/(o.h*np.maximum(np.maximum(o.s12,.5*o.ref.abs()),.3))).round(1); o['lim']=o.ref+room*o.ref.abs()+.1; o['fill']=(o.px<=o.lim)&o.px.notna(); return o
def pnl(o,first,last,imp=1.):
    f=o.fill.values; mwh=np.where(f,o.q*o.h,0); gross=np.where(f,mwh*(o.pay-o.px)-imp*(o.q+.1*o.px.abs()*mwh),0); cost=3.87+np.where(f,6.18,0)+.02*mwh
    r=pd.DataFrame(dict(gross=gross,cost=cost,mwh=mwh,m=o.m.values)).groupby('m').sum().reindex(pd.period_range(first,last,freq='M').astype(str),fill_value=0.); r.index=pd.to_datetime(r.index); return r
def report(name,o,first,last,note='',log=True):
    r=pnl(o,first,last); s=desk.score(r,lags=1,best=1,freq='MS'); s2=desk.score(pnl(o,first,last,2.),lags=1,best=1,freq='MS'); s0=desk.score(pnl(o,first,last,0.),lags=1,best=1,freq='MS')
    row=[name,first,last,len(o),round(o.fill.mean(),2),round(s['mwh']/1e6,2),round(s['net']/1e3),round(s['net_per_mwh'],3),round(s['t'],2),round(s0['t'],2),round(s2['net']/1e3),round(s['half1']/1e3),round(s['half2']/1e3),round(s['net_ex_best']/1e3),round(s['worst']/1e3),note]
    print(*row[:-1],{k:round(v/1e3) for k,v in s['by_year'].items()},flush=True)
    if log:
        new=not os.path.exists(TR); f=csv.writer(open(TR,'a')); new and f.writerow('version,first,last,orders,fill_share,twh,net_k,net_per_mwh,t,t_no_impact,net_double_impact_k,half1_k,half2_k,ex_best_k,worst_k,note'.split(',')); f.writerow(row)
    return r
