"""California collateral, tariff 12.6.2-12.6.3 worked out on our own past payouts: bid = MW x (max(limit,0) + credit margin);
holding = MW x (margin - min(auction price, mean past payout)). Margin = mean minus fifth percentile of the past 12 monthly payouts of the path (tariff wording; the ISO's own table is not used)."""
import pickle, numpy as np, pandas as pd, ca_base as C
S,desk=C.S,C.desk; s=pickle.load(open(f"{C.W}/store.pkl","rb")); x=pd.read_parquet(f"{C.W}/ca_base.parquet"); R=[]; prev=0.; ALL=[]
for q in C.QS:
    w=x[x.q==q].reset_index(drop=True); H=[]
    for j in range(2,14):
        m=S.add(q,-j)
        try: z=s.month(m)
        except FileNotFoundError: continue
        r=np.full(len(w),np.nan)
        for t in S.TOU:
            k=np.where((w.tou==t)&w.src.isin(z["ix"])&w.snk.isin(z["ix"]))[0]; r[k]=(z["pay"+t][[z["ix"][i] for i in w.snk.values[k]]]-z["pay"+t][[z["ix"][i] for i in w.src.values[k]]])/z["H"+t]*S.hours(q,t)
        H.append(r)
    H=np.array(H); mean=np.nanmean(H,0); mar=np.nan_to_num(mean-np.nanpercentile(H,5,axis=0)); bid=(w.mw*(np.maximum(w.limit,0)+mar)).sum(); h=(w.mw*(mar-np.minimum(np.nan_to_num(w.price),mean)))[w.fill]; hold=max(h.sum(),0.)
    R.append(dict(month=q,bid_requirement=bid,holding_requirement=hold,holding_no_netting=h.clip(lower=0).sum(),peak=max(bid,1e5)+prev,net=w.net.sum())); prev=hold; ALL.append(pd.DataFrame(dict(q=q,tou=w.tou,src=w.src,snk=w.snk,mar=mar)))
r=pd.DataFrame(R); r.round(0).to_csv("results/ca_collateral.csv",index=False)
for a,b in ((202209,202412),(202501,202512),(202601,202611)): k=r[(r.month>=a)&(r.month<=b)]; n=k.net.sum()/len(k)*12; print(a,b,"bids",round(k.bid_requirement.mean()),"hold",round(k.holding_requirement.mean()),"peak avg",round(k.peak.mean()),"peak max",round(k.peak.max()),"net/yr",round(n),"return on avg peak",round(n/k.peak.mean(),2))
a=pd.concat(ALL); a=a[a.q==202607]; m=pd.read_csv("/home/user/desk/phase2/auctions_old/docs/margin/JULY.csv",low_memory=False); a["k"]=a.src.str.replace("-APND","")+"|"+a.snk.str.replace("-APND","")+"|"+a.tou; m["k"]=m.MASTER_SOURCE+"|"+m.MASTER_SINK+"|"+m.TOU; j=a.merge(m[["k","CREDIT_MARGIN"]],on="k"); print("matched to ISO margin table",len(j),"of",len(a),"median ratio own/ISO",(j.mar/j.CREDIT_MARGIN).median(),"corr",j[["mar","CREDIT_MARGIN"]].corr(method="spearman").iloc[0,1])
def dd(v): c=np.r_[0,np.cumsum(v)]; return (c-np.maximum.accumulate(c)).min()
print("CA drawdown",dd(r.net.values)); b=pd.read_csv("results/ne_monthly_joined.csv"); print("NE drawdown 2017 on",dd(b[b.month>="2017"].net.values),"NE worst months 2017 on",b[b.month>="2017"].net.nsmallest(3).tolist())
