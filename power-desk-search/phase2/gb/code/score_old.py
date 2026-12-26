"""The one older-year score. Follows PLAN.md."""
import fit as F, base as b, pandas as pd, numpy as np
E=F.E; H=b.table_old(); H.to_parquet(b.B+"H_old.parquet"); print("complete hours",H[["da","mid","sip","wind","ndf"]].notna().all(axis=1).groupby(H.dd.dt.year).sum().to_dict())
s,e="2017-10-01","2021-06-24"
o=E.S.orders(H,s,e); o.to_parquet(b.B+"o_old.parquet")
E.show("OLDER main",E.hourly(H,o),s,e,"the planned single score")
bs=pd.read_parquet(b.B+"ext/bsuos.parquet").bsuos; E.show("OLDER with BSUoS",E.hourly(H,o,cost=0.5+bs.reindex(H.index).ffill()),s,e,"planned second line")
import glob
v=pd.concat([pd.read_parquet(p) for p in glob.glob(b.B+"bvp/bvp_*.parquet")]); v=v[v.which=="best"]
t=pd.DatetimeIndex(pd.to_datetime(v.settlementDate)).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None)+pd.to_timedelta((v.settlementPeriod-1)*30,unit="min")
f=pd.Series(v.systemSellPrice.to_numpy(float),t); f=f[~f.index.duplicated()].sort_index().resample("h").mean(); f.rename("sipf").to_frame().to_parquet(b.B+"sip_final.parquet")
H2=H.copy(); H2["sip"]=f.reindex(H.index).where(H.sip.notna()); E.show("OLDER final settlement run",E.hourly(H2,o),s,e,"planned third line")
