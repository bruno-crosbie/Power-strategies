import pandas as pd, numpy as np, engine as E
B=E.b.B; R=E.OUT+"results/"; A=pd.read_parquet(B+"A.parquet"); I=pd.date_range("2023-01-01","2026-12-23")
d=pd.DataFrame({"sold":(-A.q).groupby(A.dd).sum(),"cash_da":(-A.q*A.da).groupby(A.dd).sum(),"cash_sip":(A.q*A.sip).groupby(A.dd).sum(),"absq":A.mwh.groupby(A.dd).sum(),"sell":A.q.clip(upper=0).abs().groupby(A.dd).sum(),"buy":A.q.clip(lower=0).groupby(A.dd).sum(),"buycost":(A.q.clip(lower=0)*A.da.clip(lower=0)).groupby(A.dd).sum()}).reindex(I).fillna(0)
out=[]
for cap,n in ((120,"£120/MWh (August 2026 proposal)"),(195,"£195/MWh (November 2026 proposal)")):
    # last 7 days valued at the credit price on net sold volume, the 22 days before at actual cash owed; buys offset sells
    ei=cap*d.sold.rolling(7).sum()+(-d.cash_sip).rolling(22).sum().shift(7); cover=(ei/0.75).clip(lower=0)
    gross=cap*(24*7+24*22*0+0)/0.75
    fund=(-(d.cash_da+0)).rolling(29).sum().clip(lower=0)            # auction purchases (net of sales) paid now, Elexon pays about 29 days later
    exch=np.maximum(215*d["sell"].rolling(4).sum(),1.2*d.buycost.rolling(4).sum())   # sale add-on 215/MWh; purchases at cost plus VAT; four days for a long weekend
    tot=cover+fund+exch
    for q,l in ((.5,"median day"),(.95,"95th percentile"),(1,"worst day")): out.append(dict(credit_price=n,level=l,elexon_cover=round(cover.quantile(q)),auction_funding=round(fund.quantile(q)),exchange_margin=round(exch.quantile(q)),total_together=round(tot.quantile(q))))
o=pd.DataFrame(out); print(o.to_string()); o.to_csv(R+"capital_per_mw.csv",index=False)
n=E.daily(A,"2023-01-01","2026-12-23"); n=(n.gross-n.cost); dd=(n.cumsum()-n.cumsum().cummax()).min(); print("net/yr",n.sum()/len(n)*365.25,"dd",dd,"worst",n.min(), "1% day",n.quantile(.01), "sd",n.std(),"skew",n.skew(),"kurt",n.kurt())
# worst price a seller could face
print("all-sell day at 6000 for 4 hours:",4*6000)
