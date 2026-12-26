import pandas as pd,numpy as np; from pathlib import Path
O=Path('/home/user/power-strategies/power-desk-search/phase2/newyork/results'); d=pd.read_csv(O/'daily_v2.csv',parse_dates=['date']).set_index('date'); rng=np.random.default_rng(3)
def nwt(x,L=5):
    e=x-x.mean(); v=e@e/len(x)+2*sum((1-l/(L+1))*(e[l:]@e[:-l])/len(x) for l in range(1,L+1)); return x.mean()/np.sqrt(v/len(x))
R=[]
for lab,a,b in(('2022-24','2022','2024'),('2022-26','2022','2026'),('2025-26 (used)','2025','2026')):
    for c in('net_low','net_middle'):
        x=d.loc[a:b,c].to_numpy(); s=x.mean()/x.std()*365**.5; t=nwt(x); adj=t/(s*np.sqrt(len(x)/365)); se=s*adj
        def boot(n,B=20000,L=30): k=n//L+1; i=rng.integers(0,len(x)-L,(B,k)); return x[(i[:,:,None]+np.arange(L)).reshape(B,-1)[:,:n]]
        z=boot(365,6000); eq=z.cumsum(1); dd=(np.maximum.accumulate(np.c_[np.zeros(len(eq)),eq],1)[:,1:]-eq).max(1); 
        R.append(dict(base=lab,case=c,net_year_k=x.mean()*365/1e3,sharpe=s,t=t,months_t2=12*(2/se)**2,months_80pct_power=12*(2.486/se)**2,year_p5_k=np.quantile(eq[:,-1],.05)/1e3,half_p5_k=np.quantile(eq[:,181],.05)/1e3,p_year_loss=(eq[:,-1]<0).mean(),dd_p95_k=np.quantile(dd,.95)/1e3,dd_p99_k=np.quantile(dd,.99)/1e3))
R=pd.DataFrame(R).round(2); print(R.to_string()); R.to_csv(O/'forward_power_and_stops.csv',index=False)
x=d.net_middle; e=x['2016':].cumsum(); w=(e.cummax()-e); print('worst drawdown',w.max(),w.idxmax()); print({y:round(x[str(y)].sum()/1e3) for y in range(2016,2027)}); r=x.sort_values(); print('2025-26 best5 share',x['2025':].nlargest(5).sum()/x['2025':].sum()); print('worst',r[:4].to_dict()); print('mwh/day',d.mwh['2022':].mean()); q=x['2025':].resample('QS').sum()/1e3; print(q.round().tolist())
g=x['2004':]; print('days loss>60k since 2016',(x<-60000).sum()); y=d.loc['2026']; print('2026 gross',y.gross.sum(),'fees',y.fees.sum(),'impact',y.impact_middle.sum())
f=pd.read_csv(O/'daily_net_corrected.csv',parse_dates=['date']).set_index('date').net; print('corr v2 frozen',np.corrcoef(f['2022':],d.net_middle['2022':])[0,1])
