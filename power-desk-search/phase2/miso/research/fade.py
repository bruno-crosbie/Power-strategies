import sys; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk,pandas as pd,numpy as np
P='/home/user/power-strategies/power-desk-search/phase2/miso/results/'; R=lambda f:pd.read_csv(P+f'daily_{f}.csv',index_col=0,parse_dates=True); o,s,u=R('older_2012_2017'),R('search_2018_2024'),R('used_2025_26'); a=pd.concat([o,s,u])
def se(x): return x.mean()/desk.nw_t(x)
m,k=u.net.mean(),se(u.net)
for n,x in(('2012-17',o),('2018-24',s),('2022-24',s['2022':]),('2024',s['2024':])): e=se(x.net); print(n,'mean a day',round(x.net.mean()),'2025-26',round(m),'difference t',round((m-x.net.mean())/np.hypot(k,e),2))
S=lambda x:x.mean()/x.std()*365**.5
print('Sharpe',{n:round(S(x.net),2) for n,x in(('older',o),('search',s),('used',u))},'unseen pooled 2012-17 & 2025-26 t',round(desk.nw_t(np.r_[o.net,u.net]),2),'95% range net a year 2025-26 k',round((m-1.96*k)*.365),round((m+1.96*k)*.365))
print('2025-26 ex worst 5',round((u.net.sum()-u.net.nsmallest(5).sum())/1e3),'ex best 5',round((u.net.sum()-u.net.nlargest(5).sum())/1e3),'dd',round((u.net.cumsum()-u.net.cumsum().cummax()).min()/1e3)); 
for c in(0,.05,.076): x=u.gross-(.25+c)*u.mwh; print('impact',c,round(x.sum()/1e3),round(desk.nw_t(x),2))
y=a.groupby(a.index.year); t=pd.DataFrame(dict(net_k=y.net.sum()/1e3,gross_per_mwh=y.gross.sum()/y.mwh.sum(),net_per_mwh=y.net.sum()/y.mwh.sum(),t=y.net.apply(desk.nw_t))).round(2); t['use']=['unseen']*6+['chosen on']*4+['confirm']*3+['shown once, used']*2; t.index.name='year'; t.to_csv(P+'all_years.csv'); print(t.to_string())
r90,r365=a.net.rolling(90).sum(),a.net.rolling(365).sum(); q365=r365/a.mwh.rolling(365).sum(); c=a.net.cumsum(); d=c-c.cummax()
for nm,z in(('90-day loss over 100k',r90<-1e5),('drawdown over 200k',d<-2e5),('365-day net per MWh under 0.15',q365<.15)): print(nm,'first',[str(i.date()) for i in z.index[z&~z.shift(1,fill_value=False)]][:4],'days',int(z.sum()))
for nm,z in(('dd200',d<-2e5),('r365',q365<.15),('r90',r90<-1e5)):
    if z.any(): f=z.idxmax(); print(nm,'stop at',f.date(),'net after',round(a.net[f:].iloc[1:].sum()/1e3))
