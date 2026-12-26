from common2 import *
C=comp(); W=wbase().reshape(-1,11,24); G=np.nan_to_num(C['dap']-C['rtp']).astype(float).reshape(-1,11,24); n=len(IDX)
mo=IDX.month.to_numpy(); sea=np.where(np.isin(mo,(5,6,7,8)),0,np.where(np.isin(mo,(12,1,2)),1,2)); we=IDX.dayofweek.to_numpy()>=5
def grp(d,h): 
    if h>=23 or h<=6: return 5
    if we[d]: return 4
    return (h-7)//4
B=np.array([[grp(d,h) for h in range(24)] for d in range(n)])   # NERC holidays not separated
start=IDX.get_loc(pd.Timestamp('2021-12-31')); req=np.zeros((n,11,24)); rate={}
ms=pd.date_range('2022-01-01','2026-12-01',freq='MS'); rows=[]
for m in ms:
    e=IDX.get_loc(m)                       # history to the end of the month before the previous-month cut-off
    e=IDX.get_loc(m-pd.offsets.MonthBegin(1)); a1,a5=e-365,e-5*365; cur=np.where((IDX>=m)&(IDX<m+pd.offsets.MonthBegin(1)))[0]; s=sea[cur[0]]
    for b in range(6):
        for z in range(11):
            r=[]
            for a in(a1,a5):
                k=(sea[a:e]==s)[:,None]&(B[a:e]==b); v=G[a:e,z][k]; r.append((np.quantile(-v,.98),np.quantile(v,.97)))
            vs=max((r[0][0]+2*r[1][0])/3,0); vl=max((r[0][1]+2*r[1][1])/3,0); rows.append(dict(month=m,zone=Z[z],block=b,supply=vs,load=vl))
            K=B[cur]==b; q=W[cur,z]; req[cur,z]+=np.where(K,np.clip(q,0,None)*vs+np.clip(-q,0,None)*vl,0)
R=pd.DataFrame(rows); print('requirement $/MWh, 2025-26 mean',R[R.month>='2025'][['supply','load']].mean().round(1).to_dict()); print(R[R.month>='2025'].groupby('zone')[['supply','load']].mean().round(0).T.to_string()); print(R[R.month>='2025'].assign(s=lambda x:np.where(x.month.dt.month.isin([5,6,7,8]),'summer',np.where(x.month.dt.month.isin([12,1,2]),'winter','other'))).groupby(['s','block'])[['supply','load']].mean().round(0).T.to_string())
d=pd.Series(req.sum((1,2)),index=IDX)['2022':]; net=pd.Series((W*G-fees(W)).sum((1,2)),index=IDX)['2022':]; owed=(-net).clip(lower=0)
for D_ in(2,3):
    cap=d.rolling(D_).sum()+owed.rolling(4).sum().shift(1).fillna(0)
    for p in('2022','2023','2024','2025','2026'): print(D_,'days open',p,'mean $m',round(cap[p].mean()/1e6,2),'p95',round(cap[p].quantile(.95)/1e6,2),'max',round(cap[p].max()/1e6,2),'net/max',round(net[p].sum()/cap[p].max(),2),'net/mean',round(net[p].sum()/cap[p].mean(),2))
print('per MWh of our orders',round(float(d['2025':].sum()/np.abs(W[IDX>='2025']).sum()),1)); pd.DataFrame(dict(requirement_one_day=d.round(0),two_day_plus_owed=(d.rolling(2).sum()+owed.rolling(4).sum().shift(1)).round(0))).resample('MS').max().to_csv(OUT+'credit.csv')
