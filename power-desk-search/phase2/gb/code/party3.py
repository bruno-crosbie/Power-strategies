# do trading-only parties make money on open positions? measured from Elexon party reports, final prices
import pandas as pd, glob, numpy as np
B="/home/user/desk/phase2/gb/"; H=pd.read_parquet(B+"H_all.parquet"); R=[]; L=[]
v=pd.concat([pd.read_parquet(p) for p in glob.glob(B+"bvp/bvp_*.parquet")]); 
T=lambda d,p:pd.DatetimeIndex(pd.to_datetime(d)).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None)+pd.to_timedelta((p.astype(int)-1)*30,unit="min")
b=v[v.which=="best"]; sf=pd.Series(b.systemSellPrice.to_numpy(float),T(b.settlementDate,b.settlementPeriod)); sf=sf[~sf.index.duplicated()].sort_index()
sf.resample("h").mean().rename("sipf").to_frame().to_parquet(B+"sip_final.parquet"); sf.rename("sipf").to_frame().to_parquet(B+"sip_final_hh.parquet")
mm=pd.concat([pd.read_parquet(p) for p in sorted(glob.glob("/home/user/desk/gb/final/mid_*.parquet"))]).drop_duplicates("t",keep="last").set_index("t"); mid=mm.mid.where(mm.vol>0)
for p in sorted(glob.glob(B+"pipp/*.parquet")):
    d=pd.read_parquet(p); n=p.split("/")[-1][:-8]; name,y=n.rsplit("_",1); t=T(d.settlementDate,d.settlementPeriod); q=pd.Series(d.energyImbalanceVolume.to_numpy(float),t); q=q[~q.index.duplicated()].sort_index()
    da=H.da.reindex(q.index.floor("h")).to_numpy(); s=sf.reindex(q.index).to_numpy(); m=mid.reindex(q.index).to_numpy()
    R.append((name,y,q.abs().sum(),q.sum(),np.nansum(q*(s-da)),np.nansum(q*(s-m)))); L.append(q.rename(name))
r=pd.DataFrame(R,columns=["party","y","abs","net","v_da","v_mid"]); r.to_csv(B+"party_value.csv",index=False)
g=r[r.y!="2022"].groupby("y")[["abs","net","v_da","v_mid"]].sum(); g["per_MWh_vs_da"]=g.v_da/g["abs"]; g["per_MWh_vs_mid"]=g.v_mid/g["abs"]; print(g.round(2))
k=r[r.y.isin(["2023","2024","2025"])].groupby("party")[["abs","v_da","v_mid"]].sum(); k["da/MWh"]=k.v_da/k["abs"]; k["mid/MWh"]=k.v_mid/k["abs"]; print(k.sort_values("abs",ascending=False).round(2).to_string())
Q=pd.concat(L,axis=1,sort=True) if False else pd.concat([x.to_frame("q").assign(n=x.name) for x in L]).reset_index(names="t").groupby("t").q.agg(["sum",lambda s:s.abs().sum()]); Q.columns=["net","gross"]; Q.to_parquet(B+"trader_imb.parquet")
niv=H.niv; h=Q.resample("h").sum(); j=h.join(niv).dropna(); print("trader net vs NIV corr",j.net.corr(j.niv).round(3)); print("opposite to NIV share (net>0 long, niv>0 short system)",((np.sign(j.net)==np.sign(j.niv))).groupby(j.index.year).mean().round(3).to_dict())
