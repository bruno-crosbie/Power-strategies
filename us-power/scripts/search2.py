import sys;sys.path.insert(0,'/tmp/us/scripts')
from search1 import *
V=sys.argv[1]  # price | fund
W=X[:]
if V=='fund':
    b=pd.read_parquet('/tmp/us/D.parquet');f=['f_load','dfc','f_wind','f_solar','gap','t','hdd','cdd','ws','sr','dT','dW','nl_r','nl_d','w_r','w_d','s_d','hh'];f=[c for c in f if c in b];b['gapn']=b.gap/b.mxd;f=[c for c in f if c not in('f_load','dfc','f_wind','f_solar','gap')]
    D['b']=np.select([D.h<7,D.h<12,D.h<17,D.h<22],[0,1,2,3],3);D=D.merge(b[['m','date','b']+f],on=['m','date','b'],how='left');W=W+f
D['ym']=D.m.astype('category').cat.codes;W=W+['ym']
rng=np.random.default_rng(0);D['u']=rng.random(len(D))
mc=[1 if x.startswith('x_') or x=='lev' else 0 for x in W]
g=lambda mono:lgb.LGBMRegressor(n_estimators=150,learning_rate=.06,num_leaves=31,min_child_samples=1500,subsample=.7,subsample_freq=1,colsample_bytree=.6,reg_lambda=50,verbose=-1,n_jobs=2,random_state=1,monotone_constraints=mc if mono else None)
D['mu']=np.nan;D['sg']=np.nan
for t0 in pd.date_range('2022-01-01','2025-06-01',freq='6MS'):
    te=(D.date>=t0)&(D.date<t0+pd.DateOffset(months=6));tr=(D.date<t0-pd.Timedelta(days=2))&(D.date>='2021-03-15')&(D.u<.45)
    ls=np.log(D.s[tr].abs()/D.sc[tr]+.05);m1=g(False).fit(D.loc[tr,W],ls,sample_weight=D.w[tr])
    # scale so that sigma is a root mean square, by decile of the forecast
    q=m1.predict(D.loc[tr,W]);R=np.sqrt(np.average((D.s[tr]/D.sc[tr]/np.exp(q)).clip(-15,15)**2,weights=D.w[tr]));sg=np.exp(q)*R*D.sc[tr]
    m2=g(True).fit(D.loc[tr,W],(D.s[tr]/sg).clip(-6,6),sample_weight=D.w[tr]);D.loc[te,'sg']=np.exp(m1.predict(D.loc[te,W]))*R*D.sc[te];D.loc[te,'mu']=m2.predict(D.loc[te,W])
D[['m','hub','date','h','s','sc','w','mu','sg','da']].to_parquet(f'/tmp/us/s2_{V}.parquet')
O={}
e=D.mu*D.sg
for k in(1,1.5,2,3):
    a=((e.abs()-k).clip(lower=0)*np.sign(e)).fillna(0);O[f'kelly >{k}']=rep(a/D.sg**2,d=D);O[f'kelly sell >{k}']=rep(a.clip(lower=0)/D.sg**2,d=D);O[f'invvol >{k}']=rep((np.sign(a))/D.sg.fillna(1),d=D);O[f'invvar >{k}']=rep((np.sign(a))/D.sg.fillna(1)**2,d=D)
O['sell all invvar']=rep(1/D.sg.fillna(1e6)**2,d=D);O['sell all invvol']=rep(1/D.sg.fillna(1e6),d=D)
pd.set_option('display.width',250);print(V);print(pd.DataFrame(O).T.round(2).to_string())
