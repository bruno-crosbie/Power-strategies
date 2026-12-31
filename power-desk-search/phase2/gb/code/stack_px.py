"""System price recomputed from the published settlement stack with the net imbalance moved by x MWh (x>0: system shorter)."""
import pandas as pd, numpy as np, glob, warnings
warnings.filterwarnings("ignore"); B="/home/user/desk/phase2/gb/"
def side(x,bo):
    y=x[(x.bo==bo)&(x.arbitrageAdjustedVolume.abs()>1e-9)].copy(); y["v"]=y.arbitrageAdjustedVolume.abs()
    flag=(y.soFlag==True)|(y.cadlFlag==True); p=np.where(y.storProviderFlag==True,np.fmax(y.originalPrice.astype(float),y.reserveScarcityPrice.astype(float)),y.originalPrice.astype(float)); y["p"]=p
    un=p[~flag.to_numpy()]
    if bo=="offer": lim=un.max() if len(un) else -np.inf; y["priced"]=(~flag)|(y.p<=lim); y=y.sort_values("p",kind="stable")
    else: lim=un.min() if len(un) else np.inf; y["priced"]=(~flag)|(y.p>=lim); y=y.sort_values("p",ascending=False,kind="stable")
    return y.v.to_numpy(),y.p.to_numpy(),y.priced.to_numpy()
def price(sd,niv,repl,adj):
    v,p,k=sd["offer" if niv>0 else "bid"]; n=abs(niv); c=np.cumsum(v); 
    if not len(v): return np.nan,False
    take=np.clip(n-(c-v),0,v); q=np.where(k,take,0.0); full=c[-1]>=n-1e-6
    if q.sum()<=1e-9: return repl,full
    # dearest (offers) or cheapest (bids) 1 MWh of the priced actions left after netting
    r=q[::-1].cumsum(); w=np.clip(1-(r-q[::-1]),0,q[::-1]); return float((w*p[::-1]).sum()/w.sum())+adj,full
if __name__=="__main__":
    X=[-25,-20,-15,-10,-7.5,-5,-2.5,-1,-.5,0,.5,1,2.5,5,7.5,10,15,20,25]; R=[]
    for f in sorted(glob.glob(B+"stack/*.parquet")):
        x=pd.read_parquet(f); sd={b:side(x,b) for b in("offer","bid")}; s=x.iloc[0]; t=pd.to_datetime(f.split("/")[-1][:12],format="%Y%m%d%H%M")
        r=[t,s.sip,s.niv]; 
        for d in X: pr,full=price(sd,s.niv+d,s.repl if s.repl==s.repl else np.nan,s.adj); r.append(pr if full else np.nan)
        R.append(r)
    d=pd.DataFrame(R,columns=["t","sip","niv"]+[f"x{d}" for d in X]); d.to_parquet(B+"stack_px.parquet")
    e=d["x0"]-d.sip; print(len(d),"base error: median abs",e.abs().median().round(3),"share within £1",(e.abs()<1).mean().round(3),"mean",e.mean().round(2),"missing",d.x0.isna().mean().round(3))
    good=(e.abs()<1); print(d[good].groupby(pd.cut(d.niv,[-3000,-300,-100,0,100,300,3000]))[[f"x{k}" for k in X]].apply(lambda g:(g.sub(g.x0,axis=0)).mean()).round(2).to_string())
