import pandas as pd, glob
R=[]
for p in sorted(glob.glob("/home/user/desk/phase2/gb/bvp/pipd_*.parquet")):
    d=pd.read_parquet(p); m=p[-14:-8]
    g=d.groupby("bscPartyId").agg(ce=("creditedEnergyVolume",lambda x:x.abs().sum()),mv=("mvrnToCreditedEnergy",lambda x:x.abs().sum()),im=("energyImbalanceVolume",lambda x:x.abs().sum()),net=("energyImbalanceVolume","sum"),cf=("energyImbalanceCashflow","sum")).reset_index(); g["m"]=m; g["days"]=d.settlementDate.nunique(); g["to"]=(g.ce==0)&(g.mv==0)&(g.im>0); R.append(g)
g=pd.concat(R); g.to_parquet("/home/user/desk/phase2/gb/party_month.parquet"); g["y"]=g.m.str[:4]
y=g.groupby("y").apply(lambda x:pd.Series({"parties_trading_only":x[x.to].bscPartyId.nunique(),"trading_only_TWh":x[x.to].im.sum()/1e6,"all_TWh":x.im.sum()/1e6,"net_trading_TWh":x[x.to].net.sum()/1e6,"days":x.groupby("m").days.first().sum()})).round(3); print(y)
t=g[g.to].pivot_table(index="bscPartyId",columns="y",values="im",aggfunc="sum").fillna(0)/1e3; t["tot"]=t.sum(axis=1); print(t.sort_values("tot",ascending=False).head(25).round(0))
