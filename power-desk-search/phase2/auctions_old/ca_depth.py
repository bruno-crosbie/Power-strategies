"""California attribution from the stored paths (ca_base.py). 2025-26 months are 'used': nothing here is a test."""
import re, glob, numpy as np, pandas as pd, ca_base as C
S,desk,D,W=C.S,C.desk,C.D,C.W; x=pd.read_parquet(f"{W}/ca_base.parquet"); con=pd.read_parquet(f"{W}/ca_con.parquet")
QS=C.QS; x["year"]=x.q//100; x["moy"]=x.q%100; T=lambda m:desk.nw_t(np.asarray(m,float),1); f=x[x.fill]
def tab(k,name,extra=None):
    g=x.groupby(k); r=pd.DataFrame(dict(bids=g.size(),awards=g.fill.sum(),mwh=g.mwh.sum(),payout=g.payout.sum(),cut=g.cut.sum(),paid=g.paid.sum(),net=g.net.sum())); r["net_per_mwh"]=r.net/r.mwh
    m=x.assign(k=x[k]).pivot_table(index="q",columns="k",values="net",aggfunc="sum").reindex(QS).fillna(0); r["t"]=[T(m[c]) if k!="year" else T(m.loc[m.index//100==c,c]) for c in r.index]
    for a,b in (("net_2022_24",x.year<2025),("net_2025",x.year==2025),("net_2026",x.year==2026)): r[a]=x[b].groupby(k).net.sum()
    r=r.fillna(0).round(4); r.to_csv(f"results/ca_by_{name}.csv"); return r
m=x.groupby("q")[["bids" if "bids" in x else "fill","payout","cut","paid","gross","cost","net","mwh"]].sum(); m["net_t_cum"]=[T(m.net[:i+1]) if i>=9 else np.nan for i in range(len(m))]; m.round(2).to_csv("results/ca_monthly.csv",index_label="month")
print("all",round(m.net.sum()),"t",round(T(m.net),2),"sharpe",round(m.net.mean()/m.net.std()*12**.5,2),"| search",round(T(m.net[:28]),2),"| used",round(T(m.net[28:]),2),round((m.net[28:].mean()/m.net[28:].std())*12**.5,2))
print(tab("year","year")[["awards","mwh","payout","cut","paid","net","net_per_mwh","t"]].round(2).to_string())
print(tab("moy","calendar_month")[["net","t","net_2022_24","net_2025","net_2026"]].round(1).to_string())
x["season"]=x.moy.map(lambda k:{12:"winter",1:"winter",2:"winter",3:"spring",4:"spring",5:"spring",6:"summer",7:"summer",8:"summer"}.get(k,"autumn")); print(tab("season","season")[["net","t","net_2022_24","net_2025","net_2026"]].round(1).to_string())
print(tab("tou","onpeak_offpeak")[["net","net_per_mwh","t","net_2022_24","net_2025","net_2026"]].round(3).to_string())
# area of the main constraint: first bus number in its name (PG&E 30000-39999, SCE 24000-25999, SDG&E 22000-23999; others by name)
def area(k):
    n=[int(i) for i in re.findall(r"(?<!\d)(\d{5})(?=_)",k)]
    if n: return {3:"PG&E"}.get(n[0]//10000) or {22:"SDG&E",23:"SDG&E",24:"SCE",25:"SCE",26:"LADWP",28:"SCE",29:"SCE"}.get(n[0]//1000,"other bus")
    return "nomogram or interface"
x["area"]=x.main.map(area); print(tab("area","area")[["awards","net","t","net_2022_24","net_2025","net_2026"]].round(1).to_string())
kind=lambda s:np.where(s.str.startswith("DLAP"),"load area",np.where(s.str.startswith("TH_"),"trading hub",np.where(s.str.startswith("SLAP|^POD|^CLAP"),"other load",np.where(s.str.contains("_ASR|_2_N1|_1_N1|_5_N1|_4_N1|SP|MALIN|PALOV|MEAD|NOB",regex=True),"intertie or other node","generator node"))))
x["path_type"]=pd.Series(kind(x.src),x.index)+" to "+pd.Series(kind(x.snk),x.index); print(tab("path_type","path_type").sort_values("awards")[["awards","net","t"]].tail(8).round(1).to_string())
g=tab("main","constraint").sort_values("net"); g.reindex(g.net.abs().sort_values(ascending=False).index).head(60).to_csv("results/ca_by_constraint.csv"); 
c=["awards","net","t","net_2022_24","net_2025","net_2026"]; print(g[c].tail(10).round(1).to_string()); print(g[c].head(8).round(1).to_string()); print("share of net from top 5/10 constraints",g.net.tail(5).sum()/g.net.sum(),g.net.tail(10).sum()/g.net.sum())
for y in (2025,2026): h=x[x.year==y].groupby("main").net.sum().sort_values(); print(y,"top",h.tail(5).round(-2).to_dict(),"worst",h.head(3).round(-2).to_dict())
x["price_bin"]=np.where(~x.fill,"not filled",np.where(x.price<-50,"paid to hold (below -$50)",np.where(x.price<50,"within $50",np.where(x.price<500,"$50-500","above $500")))); print(tab("price_bin","price")[["awards","mwh","payout","paid","net","net_per_mwh","t"]].round(3).to_string())
p=f.groupby(["src","snk","tou"]).net.sum().sort_values(); print("paths",len(p),"share up",(p>0).mean().round(2),"top 10 paths",p.tail(10).sum().round(),"top 1%",p.tail(len(p)//100).sum().round(),"bottom 1%",p.head(len(p)//100).sum().round(),"total",p.sum().round())
a=f.net.sort_values(); print("awards",len(a),"win",(a>0).mean().round(3),"top1%",a.tail(len(a)//100).sum().round(),"bottom1%",a.head(len(a)//100).sum().round()); print("worst months",m.net.nsmallest(5).round().to_dict(),"best",m.net.nlargest(4).round().to_dict())
x.to_parquet(f"{W}/ca_tagged.parquet")
