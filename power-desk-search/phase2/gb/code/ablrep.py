import fit as F, pandas as pd, numpy as np, os
E=F.E; H=pd.read_parquet(E.b.B+"H_search.parquet"); H=H[H.dd<="2025-12-31"]; s,e="2023-01-01","2025-12-31"; r=[]
N={"abl_wind":"wind forecast","abl_demand":"demand forecast","abl_all_forecasts":"all forecasts","abl_solar_embedded":"embedded solar and wind forecast","abl_this_morning":"outcomes to 08:00 this morning","abl_two_days_back":"outcomes two days back","abl_past_auction_price":"past auction prices","abl_calendar":"calendar","abl_generation_mix":"gas and import flows","abl_own_price":"auction price itself (no price curve)","abl_tight":"net demand and margin","train365":"training 365 days","train730":"training 730 days","refit3":"refit every 3 months","refit12":"refit every 12 months"}
b=F.load("base"); o=F.make(b); o=o[o.dd<=e]; x=E.show("abl none",E.hourly(H,o),s,e,lg=False); r.append(("nothing (frozen rule)",x))
for k,n in N.items():
    if os.path.exists(E.b.B+f"fit/{k}.pkl"): r.append((n,E.show(k,E.hourly(H,F.make(F.load(k))),s,e,"input removed or setting moved",lg=not os.path.exists(E.b.B+"abl_logged"))))
d=pd.DataFrame([dict(removed=n,mwh=round(v["mwh"]),net=round(v["net"]),net_per_mwh=round(v["net_per_mwh"],2),t=round(v["t"],2),sharpe=round(v["sharpe"],2),y2023=v["by_year"][2023],y2024=v["by_year"][2024],y2025=v["by_year"][2025]) for n,v in r])
d.to_csv(E.OUT+"results/ablation.csv",index=False)
