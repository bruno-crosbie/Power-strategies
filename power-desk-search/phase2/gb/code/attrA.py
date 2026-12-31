import ver as V, fit as F, pandas as pd, numpy as np
I=pd.read_parquet(V.B+"H_all.parquet"); H=V.final(I); D=F.load("verA"); B0=F.load("base"); rk=V.risk(I); print("risk scale",rk.describe().round(2).to_dict())
one=pd.Series(1.0,I.index); at=D["aux"]["size"]
o=V.volume(D,H,rk); 
V.report("A part: curve only, old size cut",H,V.volume(D,H,at.reindex(I.index)),lg=True); V.report("A part: risk size only, all or nothing at 2",H,V.volume(D,H,rk,1.999,2.0),lg=True); V.report("A part: final-price target only",H,pd.Series(V.S._fills(H,F.make(D)),D["ix"]),lg=True)
