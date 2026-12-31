from versions_score import *
N=['V2 slope x2, hurdle 2x cost','V1 b, width 1','frozen']; per=(('2016-21','2016-01-01','2021-12-31'),('2022-24','2022-01-01','2024-12-31'),('2025','2025-01-01','2025-12-31'),('2026','2026-01-01','2026-12-23'),('2025-26','2025-01-01','2026-12-23'))
T=pd.concat([table(N if c!='high' else N[:1]+N[2:],c,per) for c in(None,'middle','high')])
from caps import GP,rs
R=[]
for n in N[:1]:
    W=rd(n)['2016':]; k=solve(W,'middle')[1]; b=E.pnl(W,fx); S=W.clip(lower=0).sum(axis=1); L=(-W).clip(lower=0).sum(axis=1)
    for p,a,z in per: R.append(dict(version=n,impact_case='load check (0.6 x middle)',period=p,impact_per_mwh=round(.6*k[a:z].sum()/b.mwh[a:z].sum(),3),**E.stat(b.assign(cost=b.cost+.6*k),a,z)))
    F=[]
    for m,kk in(('load check (0.6 x middle)',.6*k),('middle',k)):
        for fn,q in GP.items():
            fee=b.cost if q is None else (S+L)*rs+S*q.reindex(S.index).fillna(0)
            for p,a,z in per[2:]: F.append(dict(version=n,impact_case=m,charges=fn,period=p,**E.stat(b.assign(cost=fee+kk),a,z)))
    pd.DataFrame(F).to_csv(OUT+'version_fees_2025_26_used.csv',index=False)
    d=pd.DataFrame(dict(gross=b.gross,fees=b.cost,impact_middle=k,mwh=b.mwh)).round(2); d['net_middle']=(d.gross-d.fees-d.impact_middle).round(2); d['net_low']=(d.gross-d.fees-.6*d.impact_middle).round(2); d.to_csv(OUT+'daily_v2.csv',index_label='date')
    v=np.abs(W.to_numpy()); print('orders >=40MW share',v[v>=40].sum()/v.sum(),'mean order',v[v>0].mean(),'max',v.max(),'zones MWh/day',(W['2025':].abs().T.groupby(level=0).sum().T.mean().round()).to_dict())
T=pd.concat([T,pd.DataFrame(R)]); T['note']=np.where(T.period.isin(['2025','2026','2025-26']),'used, cannot pass',''); T.to_csv(OUT+'versions_2025_26_used.csv',index=False)
for r in T[T.period.isin(['2025','2026','2025-26'])].to_dict('records'): E.log('SHOW '+r['version'],r['period'],r,'used period; impact '+r['impact_case'])
print(T.drop(columns=['note','mwh_day']).to_string()); print(pd.DataFrame(F).pivot(index=['impact_case','charges'],columns='period',values=['net','t']).round(2).to_string())
