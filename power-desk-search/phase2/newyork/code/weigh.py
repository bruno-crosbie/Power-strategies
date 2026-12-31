import pandas as pd,numpy as np
import warnings; warnings.filterwarnings('ignore')
from common2 import *
W=wbase().reshape(-1,11,24); x=pd.read_csv(OUT+'impact_crosscheck.csv'); E6=[5,6,7,8,9,10]; f={'Central East':W[:,E6].sum(1),'New York City':W[:,9],'Long Island':W[:,10],'North':W[:,3],'West':W[:,0]}
for p,a,b in(('2016-21','2016-01-01','2021-12-31'),('2022-24','2022-01-01','2024-12-31'),('2025-26','2025-01-01','2026-08-31')):
    m=(IDX>=a)&(IDX<=b); q=x[(x.period==p)&x.interface.isin(list(f))].set_index('interface'); mw=np.abs(W[m]).sum(); ms={k:(f[k][m]**2).sum() for k in f}
    c=lambda col:sum(max(q.loc[k,col],0)/50*ms[k] for k in f)/mw
    print(p,{c_:round(c(c_),3) for c_ in('load_slope','load_slope_clipped','model_low','model_middle','model_high','virtual_slope')},{k:round(np.sqrt(v/m.sum()/24)) for k,v in ms.items()})
