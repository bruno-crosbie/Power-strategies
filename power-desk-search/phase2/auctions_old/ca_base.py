"""California depth base: rebuilds the frozen rule month by month (September 2022 to November 2026) and stores every path with its payout,
share of the payout cut, price and main constraint. Frozen code imported, not edited. Checked against the locked and search results."""
import os, sys, pickle, numpy as np, pandas as pd
R=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.join(R,"..","..","caiso_crr"),os.path.join(R,"..","..","common")]
import strategy as S, desk
D="/home/user/desk/caiso_crr/data"; W="/home/user/desk/phase2/auctions_old/caiso"
QS=[S.add(202209,k) for k in range(51)]

def detail(s,q,w,scale=1.0):
    """one row per bid: fill, price, payout, own share of the cut (each constraint's cut shared by flow), main constraint"""
    z=s.month(q);P=s.prices(q);R,o=s.cuts(q);out=[];con=[]
    for t in S.TOU:
        v=w[w.tou==t].copy(); c=P[t].reindex(v.snk).values-P[t].reindex(v.src).values
        ok=np.isfinite(c)&(np.abs(c)<3e4)&(c<=v.limit.values)&v.src.isin(z["ix"]).values&v.snk.isin(z["ix"]).values
        v["price"]=c; v["fill"]=ok; ia=v.src.map(z["ix"]).fillna(0).astype(int).values; ib=v.snk.map(z["ix"]).fillna(0).astype(int).values; mw=v.mw.values*ok
        f=z["mu"+t][:,None]*(z["B"][:,ib]-z["B"][:,ia]); F=f@mw; res=(z["pay"+t][ib]-z["pay"+t][ia])-f.sum(0); g=np.where(F>0,R,0.)
        v["payout"]=mw*(z["pay"+t][ib]-z["pay"+t][ia]); rs=float(res@mw); v["cut"]=mw*(g@f+(o*res if rs>0 else 0.)); v["paid"]=np.where(ok,c*mw,0.); v["mwh"]=mw*S.hours(q,t); v["pos"]=mw*np.maximum(f,0).sum(0)
        k=np.abs(f).argmax(0); v["main"]=np.array(z["keys"])[k]; v["main_share"]=np.abs(f).max(0)/np.maximum(np.abs(f).sum(0),1e-9); v["tou"]=t; out.append(v)
        con.append(pd.DataFrame(dict(q=q,tou=t,con=z["keys"]+["(not attributed)"],flow=np.r_[F,rs],cut=np.r_[R*np.maximum(F,0),o*max(rs,0)],rate=np.r_[R,o],mu=np.r_[z["mu"+t],0.])))
    x=pd.concat(out); x["q"]=q; x["cost"]=S.BID_FEE+S.SERVICE*x.mwh; x["gross"]=x.payout-x.cut-x.paid; x["net"]=x.gross-x.cost
    return x.reset_index(drop=True),pd.concat(con)

if __name__=="__main__":
    s=S.Store(D); X=[];C=[];B=[]
    for q in QS:
        w=s.book(q); x,c=detail(s,q,w); X.append(x); C.append(c); print(q,len(w),int(x.fill.sum()),round(x.net.sum()),flush=True)
    X=pd.concat(X,ignore_index=True); X.to_parquet(f"{W}/ca_base.parquet"); pd.concat(C,ignore_index=True).to_parquet(f"{W}/ca_con.parquet")
    s.p={};pickle.dump(s,open(f"{W}/store.pkl","wb"),protocol=5)
    m=X.groupby("q")[["gross","cost","mwh"]].sum(); r=pd.concat([pd.read_csv(os.path.join(R,"..","..","results",f)) for f in ("crr_follow_search.csv","crr_follow_locked.csv")]); r.index=pd.to_datetime(r.date).dt.strftime("%Y%m").astype(int)
    j=m.join(r[["gross","cost","mwh"]],rsuffix="_saved"); print("largest gross difference",(j.gross-j.gross_saved).abs().max(),"months compared",j.gross_saved.notna().sum()); print("net",(m.gross-m.cost).groupby(m.index//100).sum().round(0).to_dict())
