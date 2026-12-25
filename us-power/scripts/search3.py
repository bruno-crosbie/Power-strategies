"""Implementable version: size fixed before the auction, the auction price enters only through a monotone limit-price curve."""
import sys;sys.path.insert(0,'/tmp/us/scripts')
from search1 import *
FU=['t','hdd','cdd','ws','sr','dT','dW','nl_r','nl_d','w_r','w_d','s_d','hh']
def prep(D,V):
    for c in('a1','a7','a28','r7','r28'):D['l_'+c]=D[c]/D.sc
    D['l_a1a28']=(D.a1-D.a28)/D.sc
    P0=['z_s7','z_s28','z_s90','z_s365','z_sday','z_vh','l_a1','l_a7','l_a28','l_r7','l_r28','l_a1a28','rt_da','h','dow','mon'];DA=['x_a28','x_a7','x_a1','x_a7d','x_r7','x_r28','x_r2','lev']
    if V=='fund':
        b=pd.read_parquet('/tmp/us/Dfull.parquet' if 'full' in sys.argv else '/tmp/us/D.parquet')[['m','date','b']+FU];D['b']=np.select([D.h<7,D.h<12,D.h<17,D.h<22],[0,1,2,3],3);D=D.merge(b,on=['m','date','b'],how='left');P0=P0+FU
    D['mk']=D.m.map({'CAISO':0,'ERCOT':1,'ISONE':2,'MISO':3,'NYISO':4,'PJM':5,'SPP':6});P0=P0+['mk'];D['u']=np.random.default_rng(0).random(len(D));return D,P0,DA
def model(mc=None,seed=1):return lgb.LGBMRegressor(n_estimators=150,learning_rate=.06,num_leaves=31,min_child_samples=1500,subsample=.7,subsample_freq=1,colsample_bytree=.6,reg_lambda=50,verbose=-1,n_jobs=2,random_state=seed,monotone_constraints=mc)
def fitpred(D,P0,DA,tr,te,frac=.45,seed=1):
    tr=tr&(D.u<frac);r=D.s[tr]/D.sc[tr];m1=model(seed=seed).fit(D.loc[tr,P0],np.log(r.abs()+.05),sample_weight=D.w[tr]);q=np.exp(m1.predict(D.loc[tr,P0]));R=np.sqrt(np.average((r/q).clip(-15,15)**2,weights=D.w[tr]));sg=q*R*D.sc[tr]
    W=P0+DA;m2=model([0]*len(P0)+[1]*len(DA),seed).fit(D.loc[tr,W],(D.s[tr]/sg).clip(-6,6),sample_weight=D.w[tr]);s=np.exp(m1.predict(D.loc[te,P0]))*R*D.sc[te];return s,m2.predict(D.loc[te,W])*s
def pos(D,k,kind):
    a=((D.e.abs()-k).clip(lower=0)*np.sign(D.e)).fillna(0);s=D.sg.fillna(1e9)
    return {'curve':a/s**2,'curve capped':(a/s).clip(-.3,.3)/s,'step':np.sign(a)/s**2,'step vol':np.sign(a)/s,'sell curve':a.clip(lower=0)/s**2}[kind]
if __name__=='__main__':
    D,P0,DA=prep(D,sys.argv[1]);D['e']=np.nan;D['sg']=np.nan
    for t0 in pd.date_range('2022-01-01','2025-06-01',freq='6MS'):
        te=(D.date>=t0)&(D.date<t0+pd.DateOffset(months=6));D.loc[te,'sg'],D.loc[te,'e']=fitpred(D,P0,DA,(D.date<t0-pd.Timedelta(days=2))&(D.date>='2021-03-15'),te)
    D[['m','hub','date','h','s','sc','w','e','sg','da']].to_parquet(f'/tmp/us/s3_{sys.argv[1]}.parquet')
    O={f'{n} >{k}':rep(pos(D,k,n),d=D) for k in(1,2,3) for n in('curve','curve capped','step','step vol','sell curve')}
    pd.set_option('display.width',250);print(sys.argv[1]);print(pd.DataFrame(O).T.round(2).to_string())
