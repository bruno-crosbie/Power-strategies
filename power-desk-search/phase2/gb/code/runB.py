import ver as V, fit as F, pandas as pd, numpy as np
I=pd.read_parquet(V.B+"H_all.parquet"); O=pd.read_parquet(V.B+"H_old.parquet"); h=pd.read_parquet(V.B+"ext/histdem.parquet"); d=pd.to_datetime(h.SETTLEMENT_DATE,format="mixed")
t=pd.DatetimeIndex(d).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None)+pd.to_timedelta((h.SETTLEMENT_PERIOD.astype(int)-1)*30,unit="min")
for c,k in (("sol","EMBEDDED_SOLAR_GENERATION"),("ewind","EMBEDDED_WIND_GENERATION")): s=pd.Series(h[k].astype(float).to_numpy(),t); O[c]=s[~s.index.duplicated()].sort_index().resample("h").mean().reindex(O.index)
ix=pd.date_range(O.index[0],I.index[-1],freq="h"); Z=pd.concat([O,I]).reindex(ix); l=ix.tz_localize("UTC").tz_convert("Europe/London"); Z["hr"]=l.hour; Z["dd"]=(l.tz_localize(None)+pd.Timedelta(hours=1)).normalize(); Z["pos"]=Z.groupby("dd").cumcount()
H=V.final(Z); D=F.fit(Z,"2023-01-01","2026-12-23",target=H.sip,train=3500); F.save(D,"verB"); rk=V.risk(I)
o=V.report("version B",H,V.volume(D,H,rk)); pd.DataFrame(o).to_csv(V.B+"verB.csv",index=False)
