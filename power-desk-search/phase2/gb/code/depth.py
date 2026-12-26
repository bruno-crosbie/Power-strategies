import fit as F, pandas as pd, numpy as np, json
E=F.E; B=E.b.B; R=E.OUT+"results/"; H=pd.read_parquet(B+"H_all.parquet"); D=F.load("base"); o=F.make(D); h=E.hourly(H,o); h["net"]=h.gross-h.cost
sf=pd.read_parquet(B+"sip_final.parquet").sipf; ph=json.dumps
S1,E1,S2,E2="2023-01-01","2025-12-31","2026-01-01","2026-12-23"
A=h.join(H[["da","mid","sip","niv","wind","ndf","windo","dem","hr","sol"]]); A["y"]=A.dd.dt.year; A=A[A.dd>=S1]; A["per"]=np.where(A.y<2026,"2023-25","2026 used")
nw=E.desk.nw_t
def tab(key,name,df=A):
    r=[]
    for (p,k),g in df[df.q!=0].groupby(["per",key],observed=True):
        dn=g.groupby("dd").net.sum().reindex(pd.date_range(*((S1,E1) if p=="2023-25" else (S2,E2))),fill_value=0.0); r.append((p,k,round(g.mwh.sum()),round(g.net.sum()),round(g.net.sum()/g.mwh.sum(),2),round(nw(dn),2),round((g.net>0).mean(),3)))
    r=pd.DataFrame(r,columns=["period",name,"mwh","net","net_per_mwh","t","hours_won"]); r.to_csv(R+f"by_{name}.csv",index=False); print(r.to_string(index=False)); return r
A["side"]=np.where(A.q>0,"buy","sell"); A["efa"]=((A.hr+1)%24)//4+1; A["season"]=A.dd.dt.month.map(lambda m:"winter" if m in(12,1,2) else "spring" if m<6 else "summer" if m<9 else "autumn")
A["month"]=A.dd.dt.month; A["quarter"]=A.dd.dt.to_period("Q").astype(str)
A["price_level"]=pd.cut(A.da,[-500,20,50,80,110,150,5000],labels=["below 20","20-50","50-80","80-110","110-150","above 150"])
wq=A.wind.rank(pct=True); A["wind_level"]=pd.cut(A.wind/1000,[-1,3,6,9,12,30],labels=["0-3 GW","3-6","6-9","9-12","above 12"])
X,aux=F.S.features_a(H); pk=X.res_x; rk=pk.groupby(H.dd).first(); rk=rk.rolling(365,min_periods=120).rank(pct=True); A["tightness"]=pd.cut(A.dd.map(rk),[0,.25,.5,.75,.9,.97,1.01],labels=["loosest quarter","25-50%","50-75%","75-90%","90-97%","tightest 3%"])
A["wind_error"]=pd.cut((A.windo-A.wind)/1000,[-20,-2,-.7,.7,2,20],labels=["2+ GW below forecast","0.7-2 below","within 0.7","0.7-2 above","2+ above"])
A["dem_error"]=pd.cut((H.ndf-0).reindex(A.index)*0+((A.dem-A.ndf)/1000-((A.dem-A.ndf)/1000).groupby(A.y).transform("median")),[-20,-2,-.7,.7,2,20],labels=["2+ GW below forecast","0.7-2 below","within 0.7","0.7-2 above","2+ above"])
A["system"]=pd.cut(A.niv,[-9999,-300,-100,100,300,9999],labels=["long 300+","long 100-300","within 100","short 100-300","short 300+"])
for k,n in (("y","year"),("season","season"),("efa","block"),("side","side"),("price_level","price_level"),("wind_level","wind_level"),("tightness","tightness"),("wind_error","wind_error"),("dem_error","demand_error"),("system","system_length"),("quarter","quarter"),("hr","hour")): tab(k,n)
A["sy"]=A.side+" "+A.y.astype(str); tab("sy","side_year")
dn=A.groupby("dd")[["gross","cost","mwh","net"]].sum(); dn.round(2).to_csv(R+"daily_2023_2026.csv"); dn.groupby(dn.index.to_period("M"))[["net","mwh"]].sum().round(1).to_csv(R+"monthly.csv")
A.to_parquet(B+"A.parquet")
