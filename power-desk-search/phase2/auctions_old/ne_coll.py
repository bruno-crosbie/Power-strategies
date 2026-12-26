"""New England collateral from the financial assurance policy: 1.645 x standard deviation of 36 monthly average congestion differences x hours x MW,
x1.2 for counter-flow (memo of September 2017: initial multipliers; current posted values not checked). Bids and awards both count; netting of opposite paths ignored."""
import ne_fast as Q, numpy as np, pandas as pd
F=Q.load(); S=Q.S; x=pd.read_parquet(f"{Q.N.W}/base_joined.parquet"); x["am"]=pd.PeriodIndex(x.auction,freq="M"); x["pm"]=pd.PeriodIndex(x.month,freq="M"); x=x[x.am>="2017-01"].reset_index(drop=True)
sd=np.zeros(len(x)); H={k:v/S._hours(*k) for k,v in F.mon.items()}
for (a,c),i in x.groupby(["am","cls"]).indices.items():
    k=[(a-j,c) for j in range(2,38) if (a-j,c) in H]; Z=np.array([H[z][x.snk.values[i]]-H[z][x.src.values[i]] for z in k]); import warnings; warnings.simplefilter("ignore"); sd[i]=np.nan_to_num(np.nanstd(Z,0))
h=np.array([S._hours(m,c) for m,c in zip(x.pm,x.cls)]); ref=np.where(np.isfinite(x.price),x.price,x.ref); x["fa"]=1.645*sd*h*x.mw*np.where(ref<0,1.2,1.0)
def path(part):
    y=x if part=="book" else x[x.rule=="forward"]; R=[]
    for A in pd.period_range("2017-01","2026-11",freq="M"):
        b=y[y.am==A].fa.sum(); held=y[(y.am<A)&y.fill&(y.pm>=A-1)].fa.sum(); aft=y[(y.am<=A)&y.fill&(y.pm>=A-1)].fa.sum(); R.append((str(A),b+held,aft))
    r=pd.DataFrame(R,columns=["auction","at_bid_close","after_award"]); return r
N=[]
for p in ("book","forward"):
    r=path(p); r["part"]=p; N.append(r); y=x if p=="book" else x[x.rule=="forward"]
    for a,b in (("2017","2020"),("2021","2024"),("2025","2026")):
        q=r[(r.auction>=a)&(r.auction<=b+"-12")]; n=y[(y.pm.dt.year>=int(a))&(y.pm.dt.year<=int(b))].net.sum(); yrs=len(q)/12; print(p,a,b,"average at close",round(q.at_bid_close.mean()),"peak",round(q.at_bid_close.max()),"after award avg",round(q.after_award.mean()),"net/yr",round(n/yrs),"return on average",round(n/yrs/q.at_bid_close.mean(),2),"on peak",round(n/yrs/q.at_bid_close.max(),2))
pd.concat(N).round(0).to_csv("results/ne_collateral.csv",index=False)
i=F.ix[4416],F.ix[768]; v=[float(H[pd.Period("2015-08")-j,"ONPEAK"][i[1]]-H[pd.Period("2015-08")-j,"ONPEAK"][i[0]]) for j in range(2,38) if (pd.Period("2015-08")-j,"ONPEAK") in H]; print("August 2015 path: assurance the policy would ask, 10 MW",round(1.645*1.2*np.nanstd(v)*S._hours(pd.Period("2015-08"),"ONPEAK")*10),"months",len(v))
