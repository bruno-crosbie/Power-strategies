"""Final load, wind and solar models for California, plus the history files the live job needs."""
import json
OUT=str(__import__('pathlib').Path(__file__).resolve().parent)+'/'
s=open('/tmp/us/scripts/models.py').read().split("D['load_r']=")[0].replace("M=list(HUB);","M=['CAISO'];");s2="D['load_r']="+open('/tmp/us/scripts/models.py').read().split("D['load_r']=")[1].split("D['f_load']=")[0]
exec(s);exec(s2)
D['wind_l2r']=D.wind_l2/D.cap_w;D['solar_l2r']=D.solar_l2/D.cap_s
tr=(D.date>='2021-01-01')&(D.date<=pd.Timestamp('2026-12-23'))&D.t.notna();F={'load':('load_r',base+['demand_l2r','demand_l7r']),'wind':('wind_r',base+['wind_l2r']),'solar':('solar_r',base+['solar_l2r'])}
for n,(t,f) in F.items():
    k=tr&D[t].notna();gb().fit(D.loc[k,f],D.loc[k,t]).booster_.save_model(f'{OUT}models/{n}.txt');print(n,int(k.sum()))
json.dump({n:f for n,(t,f) in F.items()},open(OUT+'models/stage1.json','w'))
b=pd.read_parquet('/tmp/us/Dfull.parquet');b=b[(b.m=='CAISO')&(b.date<='2026-12-23')];g=b.groupby('date').agg(heat=('hdd','mean'),cool=('cdd','mean'),net=('nl_r','max')).dropna(how='all').round(5);g.to_csv(OUT+'data/stress_history.csv')
e=pd.read_parquet('/tmp/us/eia930.parquet').loc['CAISO'].reset_index();e=e[e.date>='2025-11-15'][['date','h','demand','dfc','wind','solar']];e.to_csv(OUT+'data/demand.csv',index=False)
n=pd.read_parquet('/tmp/us/new_prices.parquet');n=n[(n.m=='CAISO')&(n.date>='2025-11-15')&(n.date<='2026-12-23')];n[['date','h','hub','da','rt']].round(4).to_csv(OUT+'data/prices.csv',index=False);print(len(g),len(e),len(n))
