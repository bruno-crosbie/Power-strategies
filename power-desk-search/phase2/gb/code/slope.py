import pandas as pd, numpy as np
B="/home/user/desk/phase2/gb/"; H=pd.read_parquet(B+"H_search.parquet"); H=H[(H.dd>="2023-01-01")]; r=(H.ndf-H.wind)
x=pd.DataFrame({"d":H.da.diff(24),"r":r.diff(24),"lv":r}).dropna(); x=x[x.d.abs()<100]
for a,b in ((0,.25),(.25,.5),(.5,.75),(.75,.95),(.95,1)): 
    z=x[(x.lv>=x.lv.quantile(a))&(x.lv<=x.lv.quantile(b))]; print(a,b,"£/MWh per GW",round(np.cov(z.d,z.r)[0,1]/z.r.var()*1000,2))
k=np.cov(x.d,x.r)[0,1]/x.r.var(); print("all",k*1000); open(B+"da_slope.txt","w").write(str(k))
