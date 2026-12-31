import pandas as pd, numpy as np, engine as E
B=E.b.B; d=pd.read_csv(E.OUT+"results/daily_2023_2026.csv",index_col=0,parse_dates=True); n=(d.gross-d.cost).to_numpy(); rng=np.random.default_rng(1)
m=n.mean(); print("mean",m,"sd",n.std())
def sim(edge,T=365,N=20000,L=7):
    x=n-m+edge; k=int(np.ceil(T/L)); s=rng.integers(0,len(x)-L,(N,k)); y=x[(s[...,None]+np.arange(L)).reshape(N,-1)][:,:T]; c=y.cumsum(1); dd=(np.maximum.accumulate(np.maximum(c,0),1)-c); return c,dd
r=[]
for nm,e in (("measured 2023-26",m),("half of it",m/2),("nothing",0.0),("losing half",-m/2)):
    for T in (182,365,730):
        c,dd=sim(e,T); q=dd.max(1); r.append(dict(true_edge=nm,months=round(T/30.4),dd_median=round(np.median(q)),dd95=round(np.quantile(q,.95)),p_stop_4000=round((q>4000).mean(),3),p_stop_5000=round((q>5000).mean(),3),p_stop_6000=round((q>6000).mean(),3),p_loss=round((c[:,-1]<0).mean(),3)))
r=pd.DataFrame(r); print(r.to_string()); r.to_csv(E.OUT+"results/stop_rule.csv",index=False)
for S in (2.8,2.0,1.5,1.0,.7): print("Sharpe",S,"months for t 1.645 at 80%",round(((1.645+.84)/S)**2*12,1),"t 2 at 80%",round(((2+.84)/S)**2*12,1),"t2.5 50%",round((2.5/S)**2*12,1))
