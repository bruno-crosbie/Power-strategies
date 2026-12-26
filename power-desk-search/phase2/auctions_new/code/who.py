"""Profit of every award (no funding cut, no costs) by holder class, product and year."""
import sys; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/auctions_new')
import transfer as T, numpy as np, pandas as pd
name=sys.argv[1]; mk=T.Market(name).load()
A=mk.A
if name=='miso':      # add the annual auctions
    a=pd.read_parquet('miso/awards.parquet'); a=a[a.auc.astype(str).str.startswith('Annual')].rename(columns={"MarketParticipant":"mp","Source":"src","Sink":"snk","Type":"bs","Class":"cls","MW":"mw","ClearingPrice":"px"})
    a['am']=pd.PeriodIndex(('20'+a.auc.astype(str).str[6:8]+'-06'),freq='M'); a['pm']=pd.PeriodIndex(a.StartDate.dt.to_period('M'),freq='M'); a['n']=3; a['cls']=a.cls.astype(str).map({'Peak':'ON','Off-peak':'OFF'}); a['kind']='A'; A=A.assign(kind='M'); A=pd.concat([A,a])
cols=['am','pm','n','cls','mp','src','snk','bs','mw','px','kind']+(['rnd'] if name=='spp' else []); A=A[cols].copy()
mon=mk.month; ix=pd.Index(mon.columns.astype(str)); s=ix.get_indexer(A.src.astype(str)); t=ix.get_indexer(A.snk.astype(str)); pay=np.zeros(len(A)); V={k:mon.loc[k].values for k in mon.index}
c=A.cls.astype(str).values; pm=A.pm.values; n=A.n.values
key=pd.DataFrame(dict(pm=pd.PeriodIndex(A.pm).asi8,n=n,c=c)); 
for (p,k,cc),i in key.groupby(['pm','n','c']).indices.items():
    q=pd.Period(ordinal=p,freq='M'); z=np.zeros(len(i))
    for j in range(k):
        v=V.get((q+j,cc))
        if v is None: z[:]=np.nan; break
        v=np.append(v,np.nan); z+=np.nan_to_num(v[t[i]])-np.nan_to_num(v[s[i]])
    pay[i]=z
A['pay']=pay; sg=np.where(A.bs.astype(str)=='BUY',1,-1); A['pnl']=sg*A.mw*(A.pay-A.px); A['cost']=sg*A.mw*A.px; A['payout']=sg*A.mw*A.pay
h=np.zeros(len(A))
for (p,k,cc),i in key.groupby(['pm','n','c']).indices.items(): h[i]=sum(mk.hrs[pd.Period(ordinal=p,freq='M')+j][cc] for j in range(k) if pd.Period(ordinal=p,freq='M')+j in mk.hrs)
A['mwh']=A.mw*h
L=pd.read_csv(f'{name}/load.csv'); L=L[(L.share>=.5)|(L['named'] if 'named' in L else False)]; ls=set(L.mp.astype(str))
A['load']=A.mp.astype(str).isin(ls); A['prod']=np.where(A.kind=='A','annual',np.where(pd.PeriodIndex(A.am)==pd.PeriodIndex(A.pm),'prompt',np.where(A.n>1,'later season','later month'))); A['yr']=pd.PeriodIndex(A.pm).year
A.to_parquet(f'{name}/pnl.parquet')
g=A.groupby(['prod','load','bs'],observed=True).agg(rows=('mw','size'),mwh=('mwh','sum'),cost=('cost','sum'),payout=('payout','sum'),pnl=('pnl','sum')); g['per_mwh']=g.pnl/g.mwh; print((g.assign(mwh=g.mwh/1e6,cost=g.cost/1e6,payout=g.payout/1e6,pnl=g.pnl/1e6)).round(2).to_string())
g=A.groupby(['prod','load','yr'],observed=True).pnl.sum().unstack()/1e6; print(g.round(1).to_string())
g=A.groupby(['yr','prod','load','bs'],observed=True)[['mwh','cost','payout','pnl']].sum().reset_index(); g.round(0).to_csv(f'/home/user/power-strategies/power-desk-search/phase2/auctions_new/results/who_{name}.csv',index=False)
f=A.groupby('mp',observed=True).agg(pnl=('pnl','sum'),mwh=('mwh','sum'),load=('load','first')).sort_values('pnl'); print((f.pnl/1e6).describe().round(2).to_dict()); print(f.assign(pnl=f.pnl/1e6,mwh=f.mwh/1e6).round(1).iloc[list(range(12))+list(range(-15,0))].to_string())
