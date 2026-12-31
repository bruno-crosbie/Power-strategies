"""Older years for version B: writes older.parquet from the tables of the older-year test. Usage: make_older.py <folder>"""
import sys, ver as V, pandas as pd
O=pd.read_parquet(V.B+"H_old.parquet"); h=pd.read_parquet(V.B+"ext/histdem.parquet"); d=pd.to_datetime(h.SETTLEMENT_DATE,format="mixed")
t=pd.DatetimeIndex(d).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None)+pd.to_timedelta((h.SETTLEMENT_PERIOD.astype(int)-1)*30,unit="min")
for c,k in (("sol","EMBEDDED_SOLAR_GENERATION"),("ewind","EMBEDDED_WIND_GENERATION")): s=pd.Series(h[k].astype(float).to_numpy(),t); O[c]=s[~s.index.duplicated()].sort_index().resample("h").mean().reindex(O.index)
O["sip_final"]=V.final(O).sip; O.to_parquet(sys.argv[1]+"/older.parquet"); print(O.shape)
