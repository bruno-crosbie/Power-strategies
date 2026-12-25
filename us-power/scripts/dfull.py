"""Weather and demand inputs for all markets to December 2026 (no price outcome used)."""
src=open('/tmp/us/scripts/models.py').read();a=src.split("D['f_err']=wf(")[0];b=[l for l in src.splitlines() if l.startswith("D['nl']=")][0]
exec(a);exec(b);D[['m','date','b','t','hdd','cdd','ws','sr','dT','dW','nl_r','nl_d','w_r','w_d','s_d','hh']].to_parquet('/tmp/us/Dfull.parquet');z=D[(D.date>='2025-06-24')&(D.date<='2026-12-19')];print(z[['t','nl_r','w_r','hh']].isna().groupby(z.m).mean().round(3))
