import engine as E, pandas as pd, numpy as np
pd.set_option("display.width",250); B=E.b.B; R=E.OUT+"results/"; A=pd.read_parquet(B+"A.parquet"); H=pd.read_parquet(B+"H_all.parquet"); A["pn"]=A.net
r=[]
for d,g in A[A.q!=0].groupby("dd"):
    w=g.net.idxmin(); r.append((d,g.net.sum(),g.mwh.sum(),(g.q>0).sum(),(g.q<0).sum(),g.net.min(),w,g.da[w],g.mid[w],g.sip[w],g.niv[w],(g.windo-g.wind).mean()/1000,((g.dem-g.ndf).mean())/1000,g.q[w]))
r=pd.DataFrame(r,columns=["day","net","mwh","hours_bought","hours_sold","worst_hour_net","worst_hour_utc","auction","market_index","system_price","net_imbalance_mwh","wind_error_gw","demand_gap_gw","q"]); med=r.demand_gap_gw.median(); r["demand_error_gw"]=r.demand_gap_gw-med; r=r.drop(columns="demand_gap_gw")
w=r.nsmallest(20,"net").round(2); print(w.to_string()); w.to_csv(R+"worst_days_raw.csv",index=False); print("BEST"); print(r.nlargest(12,"net").round(2).to_string())
q4=A[(A.dd>="2026-07-01")&(A.q!=0)].copy(); q4["m"]=q4.dd.dt.to_period("M").astype(str)
print(q4.groupby(["m","side"]).agg(n=("net","sum"),mwh=("mwh","sum"),da=("da","mean"),mid=("mid","mean"),sip=("sip","mean"),niv=("niv","mean")).round(1))
print(q4[q4.dd>="2026-10-01"].groupby(["m","efa"]).net.sum().unstack().round(0))
a=H[H.dd>="2025-01-01"]; print(a.groupby(a.dd.dt.to_period("Q")).agg(da=("da","mean"),mid=("mid","mean"),sip=("sip","mean"),absniv=("niv",lambda s:s.abs().mean()),niv=("niv","mean"),sd=("sip",lambda s:s.std())).round(1)); g=(a.sip-a.da); print(g.groupby(a.dd.dt.to_period("Q")).agg(["mean",lambda s:s.abs().mean()]).round(1))
dd=A.groupby("dd").net.sum(); z=dd[dd.index>="2026-10-01"]; print("Q4 26: total",z.sum().round(),"best 5",z.nlargest(5).round().to_dict(),"median",z.median())
# other traders on the same side?
T=pd.read_parquet(B+"trader_imb.parquet").resample("h").sum(); j=A.join(T[["net","gross"]].rename(columns={"net":"tnet","gross":"tgross"})); j=j[j.q!=0]; j["same"]=np.sign(j.q)==np.sign(j.tnet)
print("traders same side",j.groupby("y").same.mean().round(3).to_dict()," corr",j.groupby("y")[["q","tnet"]].corr().iloc[0::2,1].round(3).to_dict()); print(j.groupby(["per","same"]).agg(net=("pn","sum"),mwh=("mwh","sum")).assign(per=lambda x:x.net/x.mwh).round(2))
j["crowd"]=pd.cut(np.sign(j.q)*j.tnet,[-9e3,-150,-50,0,50,150,9e3]); print(j.groupby(["per","crowd"],observed=True).agg(net=("pn","sum"),mwh=("mwh","sum")).assign(per=lambda x:x.net/x.mwh).round(2))
