import ver as V, fit as F, pandas as pd, numpy as np
E=V.E; nw=E.desk.nw_t; I=pd.read_parquet(V.B+"H_all.parquet"); H=V.final(I); o=F.make(F.load("base")); O=pd.read_parquet(V.B+"H_old.parquet"); Of=V.final(O); oo=pd.read_parquet(V.B+"o_old.parquet"); r=[]
for y in range(2017,2027):
    a,b=max(f"{y}-01-01","2017-10-01"),min(f"{y}-12-31","2021-06-24" if y<2022 else "2026-12-23")
    if y==2022: a="2022-10-01"
    A,B_,q=(O,Of,oo) if y<2022 else (I,H,o); i=E.daily(E.hourly(A,q),a,b); f=E.daily(E.hourly(B_,q),a,b); n,m=i.gross-i.cost,f.gross-f.cost
    r.append((y,a,b,"older, unseen" if y<2022 else "search" if y<2026 else "locked, scored once",round(i.mwh.sum()),round(n.sum()),round(n.sum()/i.mwh.sum(),2),round(nw(n),2),round(m.sum()),round(m.sum()/f.mwh.sum(),2),round(nw(m),2)))
r=pd.DataFrame(r,columns=["year","from","to","status","mwh","net_first_price","per_mwh_first_price","t_first_price","net_final_price","per_mwh_final_price","t_final_price"]); print(r.to_string()); r.to_csv(E.OUT+"results/by_year_all.csv",index=False)
t=pd.read_csv(V.B+"party_value.csv"); g=t.groupby("y")[["abs","net","v_da","v_mid"]].sum(); g["per_mwh_vs_auction"]=g.v_da/g["abs"]; g["per_mwh_vs_index"]=g.v_mid/g["abs"]; g=g.round(2).reset_index().rename(columns={"y":"year","abs":"gross_position_mwh","net":"net_position_mwh","v_da":"value_against_auction","v_mid":"value_against_index"}); print(g); g.to_csv(E.OUT+"results/traders_value.csv",index=False)
m=pd.read_parquet(V.B+"party_month.parquet"); m["y"]=m.m.str[:4]; x=m[m.to].groupby("y").agg(parties=("bscPartyId","nunique"),open_twh=("im",lambda s:s.sum()/1e6),net_twh=("net",lambda s:s.sum()/1e6)).round(3); x["share_of_all_open_positions"]=(m[m.to].groupby("y").im.sum()/m.groupby("y").im.sum()).round(3); x.to_csv(E.OUT+"results/traders_count.csv"); print(x)
k=t[t.y.isin(["2023","2024","2025"])].groupby("party")[["abs","v_da"]].sum(); print("largest",len(k),"in profit",(k.v_da>0).sum(),"top share",k.v_da.nlargest(1).sum()/k.v_da.sum()); z=t[t.party!="EDTC"].groupby("y")[["abs","v_da"]].sum(); print("without largest",(z.v_da/z["abs"]).round(2).to_dict())
