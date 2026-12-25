"""New England day-ahead premium by year. Looked at after the second test, so it is a lead and not a test."""
import pandas as pd,numpy as np,json,statsmodels.api as sm
R='/tmp/us/';d=pd.read_parquet(R+'isone_all.parquet').dropna();d=d[d.index.get_level_values(0)>='2021-01-01'];s=(d.da-d.rt).groupby(level=0).mean()
UP={2021:1.02,2022:1.02,2023:.83,2024:.75,2025:.63,2026:.63}  # uplift charge per MWh, ISO-NE external market monitor 2025 report, table 2; 2021 and 2026 use the nearest year
def st(x):
    w=sm.OLS(x.values,np.ones(len(x))).fit(cov_type='HAC',cov_kwds={'maxlags':5});return dict(n=len(x),mean=float(x.mean()),t=float(w.tvalues[0]),ex5=float((x.sum()-x.nlargest(5).sum())/len(x)))
net=s-s.index.year.map(UP).values;o=dict(years=[dict(y=int(y),gross=float(g.mean()),net=float(net[g.index].mean()),n=len(g)) for y,g in s.groupby(s.index.year)],gross=st(s),net=st(net),net_new=st(net[net.index>='2025-06-24']))
h=d.index.get_level_values('h');o['hours']=[float(v) for v in (d.da-d.rt).groupby(h).mean()]
json.dump(o,open(R+'premium.json','w'));print(json.dumps(o))
