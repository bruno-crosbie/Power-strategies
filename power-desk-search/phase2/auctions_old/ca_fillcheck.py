"""Were California bids above the node price difference awarded in full? Public bids against published awards, September 2022 to December 2024, by path."""
import numpy as np, pandas as pd, ca_base as C
S=C.S; s=S.Store(C.D); R=[]
for q in C.QS[:28]:
    b=pd.read_parquet(f"{C.W}/bids/{q}.parquet"); b["tou"]=np.where(b.TIME_OF_USE.str.upper().str.startswith("ON"),"ON","OFF"); b=b.sort_values(["tou","PSEUDO_CRR_BIDID","SEGMENT_ID"]); aw=s.awards(q,"Monthly"); aw=aw[aw.CRR_TYPE=="AUC"]
    for t in S.TOU:
        P=s.prices(q)[t]; k=b[b.tou==t]; c=P.reindex(k.SINK_MRID).values-P.reindex(k.SOURCE_MRID).values; i=k.PSEUDO_CRR_BIDID.values; p=k.CRR_PRICE.values.astype(float); m=k.CRR_QUANTITY.values.astype(float); j=np.where(np.r_[False,i[1:]==i[:-1]]&np.isfinite(c)&(np.abs(c)<3e4))[0]
        dq=np.maximum(m[j]-m[j-1],0); lo=p[j]; hi=p[j-1]; d=pd.DataFrame(dict(key=k.SOURCE_MRID.values[j]+"|"+k.SINK_MRID.values[j],c=c[j],dq=dq,lo=lo,step=dq*(lo>c[j]),line=dq*np.where(hi>lo,np.clip((hi-c[j])/np.maximum(hi-lo,1e-9),0,1),lo>c[j]),below=np.where(lo<=c[j],lo-c[j],-1e9),margin=np.where(lo>c[j],lo-c[j],1e9)))
        g=d.groupby("key").agg(c=("c","first"),step=("step","sum"),line=("line","sum"),margin=("margin","min"),below=("below","max"),bid=("dq","sum")); g["award"]=aw[aw.TIME_OF_USE==t].groupby(aw.SOURCE_APNODE_ID.astype(str)+"|"+aw.SINK_APNODE_ID.astype(str)).MW_AMOUNT.sum(); g["q"]=q; g["tou"]=t; R.append(g.fillna({"award":0.}).reset_index())
r=pd.concat(R); print("MW awarded",r.award.sum().round(),"cleared, step reading",r.step.sum().round(),"line reading",r.line.sum().round(),"corr step",np.corrcoef(r.step,r.award)[0,1].round(3),"line",np.corrcoef(r.line,r.award)[0,1].round(3))
z=r[(r.step>.05)]; z=z.assign(ratio=(z.award/z.step).clip(upper=2)); print("paths whose lowest winning bid is above the price by:"); print(z.groupby(pd.cut(z.margin,[0,1,5,20,50,100,500,1e8])).agg(paths=("step","size"),mw=("step","sum"),award=("award","sum"),full=("ratio",lambda v:(v>.98).mean()),none=("ratio",lambda v:(v<.02).mean())).round(2).to_string())
y=r[(r.step<=.001)&(r.bid>.05)]; print("paths with every bid below the price:",len(y),"with an award",(y.award>.05).mean().round(3)); r.to_parquet(f"{C.W}/ca_fillcheck.parquet")
