# forward.py orders rebuilt with later data removed must equal the back-test
import sys; sys.path.insert(0,"/home/user/power-strategies/power-desk-search/phase2/gb"); import forward as W, ver as V, fit as F, pandas as pd, numpy as np
I=pd.read_parquet(V.B+"H_all.parquet"); H=V.final(I); D=F.load("verA"); rk=V.risk(I); va=V.volume(D,H,rk); fr=pd.Series(V.S._fills(H,F.make(F.load("base"))),F.load("base")["ix"])
vb=V.volume(F.load("verB"),H,rk)
for d in ("2023-03-26","2024-07-09","2025-10-26","2026-12-15"):
    d=pd.Timestamp(d); m=d.replace(day=1); J=I[I.dd<=d].copy(); 
    # remove what is not known at 09:15 the day before: outcomes after 08:00 UK of D-1 and the auction price of D
    cut=(d-pd.Timedelta(days=1)+pd.Timedelta(hours=8)).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None)
    J.loc[J.index>=cut,["sip","mid","niv","nimp","gas","windo","dem"]]=np.nan; J.loc[J.dd==d,"da"]=np.nan
    o=W.make(J,H.sip,d,"/home/user/desk/gb_forward"); q=W.fills(o,I.da); a=q.xs("A").reindex(I.index[I.dd==d]).fillna(0); f=q[q.index.get_level_values(0)=="frozen"].droplevel(0).reindex(I.index[I.dd==d]).fillna(0)
    b=q.xs("B").reindex(a.index).fillna(0); print("B",round((b-vb.reindex(b.index)).abs().max(),3),end=" "); print(d.date(),"A max difference",round((a-va.reindex(a.index)).abs().max(),3),"frozen",round((f-fr.reindex(f.index)).abs().max(),3),"MWh A",a.abs().sum().round(2),"frozen",f.abs().sum())
