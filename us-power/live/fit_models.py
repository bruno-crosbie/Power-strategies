"""Fit the final models on all data so far and save them for the live paper trade (us-power/live)."""
import sys,json
OUT=str(__import__('pathlib').Path(__file__).resolve().parent)+'/'
s=open('/tmp/us/scripts/third.py').read().split("def job(i):")[0]
s=s.replace("T=pd.concat(o+[N[(N.date>'2025-06-23')&(N.date<='2026-12-19')]])","SPN=pd.read_parquet('/tmp/us/spp_new.parquet');T=pd.concat(o+[N[(N.date>'2025-06-23')&(N.date<='2026-12-23')],SPN[SPN.date>'2025-06-23']])")
exec(s)
def ser(t0):
    tr=(D.date<t0-pd.Timedelta(days=2))&(D.date>='2021-03-15')&(D.u<.6);r=D.s[tr]/D.sc[tr];W=P0+DA;Q=[]
    def one(seed):
        m1=search3.model(None,seed).set_params(n_jobs=2).fit(D.loc[tr,P0],np.log(r.abs()+.05),sample_weight=D.w[tr]);q=np.exp(m1.predict(D.loc[tr,P0]));R=np.sqrt(np.average((r/q).clip(-15,15)**2,weights=D.w[tr]));sg=q*R*D.sc[tr]
        m2=search3.model([0]*len(P0)+[1]*len(DA),seed).set_params(n_jobs=2).fit(D.loc[tr,W],(D.s[tr]/sg).clip(-6,6),sample_weight=D.w[tr]);m1.booster_.save_model(f'{OUT}models/size_{seed}.txt');m2.booster_.save_model(f'{OUT}models/gap_{seed}.txt');return R
    R=Parallel(2)(delayed(one)(q) for q in(1,2));json.dump(dict(fitted_to=str((t0-pd.Timedelta(days=3)).date()),scale=R,size_features=P0,gap_features=W),open(OUT+'models/config.json','w'),indent=1);print('rows',int(tr.sum()),R)
ser(pd.Timestamp('2026-12-26'))
c=D[D.m=='CAISO'];c.to_parquet('/tmp/us/caiso_features.parquet');print(c.date.max(),len(c))
