"""New England book, one input or filter changed at a time (fast copy of the frozen rules). Rows: older / search / used / all / 2017 on."""
import ne_fast as Q, numpy as np, pandas as pd, datetime, sys
F=Q.load(); A,B="2014-03","2026-11"
PER=dict(older=(A,"2020-09"),search=("2020-10","2024-12"),used=("2025-01",B),all=(A,B),from2017=("2017-01",B))
V=[("frozen",{}),
("no copy of best firms (shadow)",dict(rules=("history","forward"))),("no history rule",dict(rules=("shadow","forward"))),("no later-month orders",dict(rules=("shadow","history"))),
("only later-month orders",dict(rules=("forward",))),
("copy every firm, not the best four",dict(spec=False)),("no one-bet-per-group filter",dict(cluster=False)),("no price limit",dict(use_limit=False)),
("no counter-flow (last price below 0 skipped)",dict(counterflow=False)),
("no minimum past payout ($10/MW)",dict(HMIN=0.)),("no cap on share of negative months",dict(HNEG=1.)),
("six months of payouts, not twelve",dict(HIST=6)),("awards one month older",dict(LAG=1)),
("limit 100% of past payout",dict(HLIM=1.)),("limit 50% of past payout",dict(HLIM=.5)),
("half position cap (5 MW)",dict(CAP=5.)),("equal MW, not risk-sized",dict(RISK=1e9,CAP=5.)),
("no own impact charged",dict(SLIP_ABS=0.,SLIP_REL=0.)),("triple own impact",dict(SLIP_ABS=3.,SLIP_REL=.3)),("no floor on low prices",dict(FLOOR=1e6)),("never gain from a lower price",dict(FLOOR=-99))]
R=[];M={}
for n,k in V:
    s={x:v for x,v in k.items() if x in("SLIP_ABS","SLIP_REL","FLOOR")}
    x=F.orders(A,B,**k)
    if s.get("FLOOR")==-99:
        y=F.settle(x); p=np.maximum(y.price,y.ref); p=p+1+.1*np.abs(p); q=np.nan_to_num(y.pay); f=y.month.map(lambda m:Q.N.FUND.get(m.year,1.)); q=np.where(q>0,q*f,q); y["gross"]=np.where(y.fill,y.mw*(q-p),0.); y["net"]=y.gross-y.cost
    else: y=F.settle(x,**s)
    r=dict(version=n,orders=len(y),fills=int(y.fill.sum()))
    for p,(a,b) in PER.items():
        z=F.score(y,a,b)[0]; r|={p+"_net":round(z["net"]),p+"_t":round(z["t"],2),p+"_net_per_mwh":round(z["net_per_mwh"],4)}
    m=F.score(y,A,B)[1]; g=m.gross-m.cost; r["all_worst"]=round(g.min()); r["all_t_without_2015_08"]=round(float(Q.desk.nw_t(g.drop(pd.Timestamp("2015-08-01")),1)),2); R.append(r); M[n]=g
    print(n,{k:v for k,v in r.items() if k.endswith(("_net","_t","08","worst"))},flush=True)
pd.DataFrame(R).to_csv("results/ne_ablation.csv",index=False)
t=open("trials.csv","a")
for r in R[1:]: t.write(f'2026-12-26,NE,ablation: {r["version"].replace(",",";")},2014-03..2026-11,pooled,{r["all_net"]},{r["all_net_per_mwh"]},{r["all_t"]},seen data; older t {r["older_t"]}; search {r["search_t"]}; used {r["used_t"]}\n')
