import sys;sys.path.insert(0,'/tmp/us/scripts')
from table import *
import lightgbm as lgb,statsmodels.api as sm,warnings;warnings.filterwarnings('ignore')
D=pd.read_parquet('/tmp/us/seen.parquet').replace([np.inf,-np.inf],np.nan);D['w']=1/D.groupby('m').hub.transform('nunique')
def rep(pos,cost=1.,d=D,ret=False):
    p=(pos*d.s-cost*pos.abs())*d.w;v=pos.abs()*d.w;q=p.groupby(d.date).sum();q=q[q.index>='2022-01-01'];k=v.groupby(d.date).sum().loc['2022-01-01':].sum()
    w=sm.OLS(q.values,np.ones(len(q))).fit(cov_type='HAC',cov_kwds={'maxlags':5});r=dict(net=q.sum()/k,t=w.tvalues[0],sh=q.mean()/q.std()*365**.5,ex5=(q.sum()-q.nlargest(5).sum())/k,share=float((v[d.date>='2022']>0).mean()))
    a=p[d.date>='2022'].groupby(d.m).sum()/v[d.date>='2022'].groupby(d.m).sum();r.update(a.round(2).to_dict());y=q.groupby(q.index.year).sum()/v.groupby(d.date).sum().loc['2022':].groupby(lambda z:z.year).sum();r.update({str(i):round(z,2) for i,z in y.items()});return (r,q) if ret else r
if __name__=='__main__':
    O={};iv=1/D.sc
    O['sell all']=rep(iv);O['sell sun 8-20']=rep(iv.where(D.h.between(8,20),0))
    for c in('z_s28','z_s90','z_s365','z_sday'):
        for k in(0,.1,.2):O[f'sign {c}>{k}']=rep((np.sign(D[c])*(D[c].abs()>k)).fillna(0)*iv)
    for c in('x_a28','x_r7','x_r28','x_a1','x_r2'):
        for k in(0,1,2):O[f'fade {c}>{k}']=rep((np.sign(D[c])*(D[c].abs()>k)).fillna(0)*iv);
        O[f'sell {c}>1']=rep((D[c]>1)*iv)
    for clip in(5,20):
        P=pd.Series(np.nan,index=D.index)
        for t0 in pd.date_range('2022-01-01','2025-06-01',freq='6MS'):
            tr=(D.date<t0-pd.Timedelta(days=2))&(D.date>='2021-03-15');te=(D.date>=t0)&(D.date<t0+pd.DateOffset(months=6))
            mod=lgb.LGBMRegressor(n_estimators=200,learning_rate=.05,num_leaves=31,min_child_samples=3000,subsample=.7,subsample_freq=1,colsample_bytree=.6,reg_lambda=50,verbose=-1,n_jobs=4,random_state=1,monotone_constraints=[1 if x.startswith('x_') or x=='lev' else 0 for x in X])
            P[te]=mod.fit(D.loc[tr,X],D.y[tr].clip(-clip,clip),sample_weight=D.w[tr]).predict(D.loc[te,X])
        D[f'P{clip}']=P;e=P*D.sc
        for k in(1,1.5,2,4):O[f'lgb{clip} >${k}']=rep((np.sign(e)*(e.abs()>k)).fillna(0)*iv)
        for k in(.15,.3):O[f'lgb{clip} >{k}s']=rep((np.sign(P)*((P.abs()>k)&(e.abs()>1))).fillna(0)*iv)
        O[f'lgb{clip} >1 sell']=rep((e>1.5)*iv)
    D[['m','hub','date','h','s','sc','w','P5','P20']].to_parquet('/tmp/us/s1.parquet')
    pd.set_option('display.width',250);print(pd.DataFrame(O).T.round(2).to_string())
