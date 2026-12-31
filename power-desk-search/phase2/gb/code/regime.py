import engine as E, pandas as pd, numpy as np, glob
B=E.b.B; A=pd.read_parquet(B+"A.parquet"); A=A[(A.per=="2023-25")]; z=np.load(B+"impact.npz"); sp=pd.concat([pd.read_parquet(p) for p in glob.glob("/home/user/desk/gb/final/sip_*.parquet")]).drop_duplicates("t",keep="last").set_index("t").niv
def imp(ix,mw):
    w=np.zeros(len(ix))
    for off in (0,30):
        b=pd.cut(sp.reindex(ix+pd.Timedelta(minutes=off)),z["bins"],labels=False).to_numpy()
        for k in range(12): m=b==k; w[m]+=(np.interp(mw/2,z["ks"],z["M"][:,k])-np.interp(-mw/2,z["ks"],z["M"][:,k]))/4
    return w
A["i10"]=imp(A.index,10); A["near"]=(sp.reindex(A.index).abs()<25).to_numpy()
r=[]
for k in ("wind_level","efa","season","tightness"):
    for v,g in A.groupby(k,observed=True): r.append((k,v,round(g.near.mean(),3),round(g.i10.mean(),2)))
r=pd.DataFrame(r,columns=["group","value","share_within_25MWh_of_balance","impact_10MW"]); print(r.to_string()); r.to_csv(E.OUT+"results/regime_by_condition.csv",index=False)
