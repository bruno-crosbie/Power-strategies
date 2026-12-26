"""Shared table builder for the second phase. table_old: 2016-2021 from older sources. table_new: first-phase table."""
import sys, os, glob, pandas as pd, numpy as np
os.environ.setdefault("OMP_NUM_THREADS","2")
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/gb'); sys.path.insert(0,'/home/user/desk/phase2/gb')
import strategy as S, desk
B="/home/user/desk/phase2/gb/"
def table_old(first="2016-03-01",last="2021-06-24",folder=B+"old",da=None,ndf=None):
    """The first-phase table with: OPSD/Nord Pool auction prices, cardinal-point (2018 on) or ENTSO-E (before) demand forecast, no embedded solar and wind forecast (set to zero, so constant inputs)."""
    idx=pd.date_range(first,pd.Timestamp(last)+pd.Timedelta(hours=23),freq="h"); L=lambda n:S._load(folder,n,None)
    H=pd.DataFrame(index=idx); h=L("sip").set_index("t").join(L("mid").set_index("t")); h.loc[~(h.vol>0),"mid"]=np.nan
    n=h.resample("h").count(); h=h.resample("h").mean()
    for c in ("sip","mid","niv"): H[c]=h[c].where(n[c]==2).reindex(idx)
    if da is None:
        o=pd.read_parquet(B+"opsd/gb.parquet")["GB_GBN_price_day_ahead"].astype(float); q=pd.read_parquet(B+"ext/n2ex_2020_21.parquet").da; da=o.combine_first(q)
    H["da"]=da.reindex(idx)
    f=L("fuel").set_index("t").resample("h").mean()
    for c in f: H[c]=f[c].reindex(idx)
    loc=idx.tz_localize("UTC").tz_convert(S.UK); H["hr"]=loc.hour; H["dd"]=(loc.tz_localize(None)+pd.Timedelta(hours=1)).normalize(); H["pos"]=H.groupby("dd").cumcount()
    cutA=(pd.DatetimeIndex(H.dd)-pd.Timedelta(days=1)+pd.Timedelta(hours=9,minutes=15)).tz_localize(S.UK).tz_convert("UTC").tz_localize(None)
    H["wind"]=S._asof(L("wind"),idx,cutA)
    if ndf is None:
        c=pd.read_parquet(B+"ext/ndf_card.parquet").v; e=pd.read_parquet(B+"ext/ndf_ent.parquet").v; ndf=c.where(c.index>="2018-01-02").combine_first(e[e.index<"2018-01-02"])
    H["ndf"]=ndf.reindex(idx); H["sol"]=0.0; H["ewind"]=0.0
    return H
