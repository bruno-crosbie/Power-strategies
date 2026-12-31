"""profit by class of holder. Classes assigned by hand from company names (main business in New England); an assumption, not published."""
import ne_fast as Q, pandas as pd, numpy as np
z=pd.read_parquet(f"{Q.N.W}/who.parquet"); z=z[~z.roseton]
T="MAG Energy|Vitol|DC Energy|Transgrid|Castleton|Mercuria|Dynasty|Saracen|EDF Trading|Citigroup|J. Aron|Macquarie|Morgan Stanley|Curio|Merrill|SociVolta|BP Energy|In Commodities|Darby|Freepoint|Umber|Five Elements|DTE Energy Tr|Torca|TEC Energy|Roctop|Endure|Shell Energy|TransAlta"
G="NextEra|Dynegy|Exelon|Constellation|Calpine Energy Services|PSEG|NRG Power|EquiPower|Revere|Brookfield|Bear Swamp|Black Bear|Brayton|H.Q. Energy|GDF Suez|TransCanada|CPV|Dominion|PPL|Bruce Power|Consolidated Edison Energy_"
L="Direct Energy|Connecticut Light|Public Service Company|Public Power|Connecticut Municipal|NRG Business|Hess|Consolidated Edison Sol|ConEdison Sol|Viridian|Green Mountain|United Illum|Integrys|Energy America|Calpine Energy Solutions|Engie Energy Marketing"
z["klass"]=np.select([z.cust.str.contains(T),z.cust.str.contains(G),z.cust.str.contains(L)],["trading firms","generation owners","retail suppliers and utilities"],"not classified")
r=z.groupby("klass").agg(holders=("cust","nunique"),mw_months=("mw","sum"),cost=("cost","sum"),payout=("pay","sum"),net=("net","sum")); r["net_per_mw_month"]=r.net/r.mw_months
m=z.pivot_table(index="pm",columns="klass",values="net",aggfunc="sum").fillna(0); r["t"]=[Q.desk.nw_t(m[k],1) for k in r.index]; r.round(2).to_csv("results/ne_who_by_class.csv"); print(r.round(2).to_string())
y=z.pivot_table(index="year",columns="klass",values="net",aggfunc="sum").round(0); y["all"]=y.sum(axis=1); y.to_csv("results/ne_who_by_class_year.csv"); print((y/1e6).round(2).to_string())
f=z.groupby(["fwd","year"]).net.sum().unstack(0)/1e6; print(f.round(2).tail(8).to_string())
m=z.groupby("pm").net.sum(); print("all holders t",round(Q.desk.nw_t(m,1),2),"months positive",(m>0).mean().round(2)); a=z.groupby("cid").net.sum()
yy=z.groupby(["cust","year"]).net.sum().unstack(); n=yy.notna().sum(axis=1); w=pd.DataFrame(dict(years=n,win=(yy>0).sum(axis=1),net=yy.sum(axis=1).round(0),mw=z.groupby("cust").mw.sum().round(0))); w["net_per_mw"]=(w.net/w.mw).round(2)
w.sort_values("net",ascending=False).to_csv("results/ne_who_by_firm.csv"); print(w[w.mw>20000].sort_values("net").iloc[np.r_[0:6,-9:0]].to_string())
