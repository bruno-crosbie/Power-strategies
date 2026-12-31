from demask import *
ALL=[];FT=[]
for m in pd.date_range('2022-01-01','2026-08-01',freq='MS'):
    r,f,_=month(m); r['m']=m; f['m']=m; ALL.append(r); FT.append(f)
r=pd.concat(ALL); f=pd.concat(FT); f.to_csv(OUT+'virtual_zone_match_fit.csv',index=False,float_format='%.4f')
r['w']=r.weight.clip(0,1.2)*r.mean_mw+1e-9
g=r.groupby(['id','side','cat','zone']).w.sum().reset_index().sort_values('w',ascending=False); tot=g.groupby(['id','side']).w.sum(); b=g.drop_duplicates(['id','side']).set_index(['id','side']); b['share']=b.w/tot; b=b.reset_index(); b.to_parquet('/home/user/desk/phase2/newyork/vzone.parquet')
print(f[f['mean_mw']>1].groupby('cat').r2.describe().round(3)); print(len(b),(b.w*(b.share>.8)).sum()/b.w.sum()); print(b.groupby(['side','cat','zone']).size().unstack())
