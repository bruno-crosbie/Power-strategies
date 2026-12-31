# effect of the forced changes, on search years only
import sys; import engine as E, pandas as pd
H=pd.read_parquet(E.b.B+"H_search.parquet"); H=H[H.dd<="2025-12-31"]; v=sys.argv[1]
if v!="frozen": H["sol"]=0.0; H["ewind"]=0.0
if v=="card": H["ndf"]=pd.read_parquet(E.b.B+"ext/ndf_card.parquet").v.reindex(H.index)
o=E.S.orders(H,"2022-10-01","2025-12-31"); o.to_parquet(E.b.B+f"o_val_{v}.parquet"); h=E.hourly(H,o); 
E.show("oldinputs:"+v,h,"2022-10-01","2025-12-31","forced-change check on search years"); E.show("oldinputs:"+v,h,"2023-01-01","2025-12-31","same")
