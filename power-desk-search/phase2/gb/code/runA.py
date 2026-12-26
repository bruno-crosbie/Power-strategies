import ver as V, fit as F, pandas as pd
I=pd.read_parquet(V.B+"H_all.parquet"); H=V.final(I); D=F.fit(I,"2023-01-01","2026-12-23",target=H.sip); F.save(D,"verA")   # inputs keep the first published price; only the target is the final price
rk=V.risk(I); fr=pd.Series(V.S._fills(H,F.make(F.load("base"))),F.load("base")["ix"]); fr=fr[fr.index>=D["ix"][0]]
o=V.report("frozen, final price",H,fr)+V.report("version A",H,V.volume(D,H,rk))
pd.DataFrame(o).to_csv(V.B+"verA.csv",index=False)
