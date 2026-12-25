import pandas as pd,numpy as np,glob,warnings;warnings.filterwarnings('ignore')
def rd(p,cols=None):
    o=[]
    for f in sorted(glob.glob('/tmp/us/lmp/'+p)):
        d=pd.read_csv(f,skiprows=3,low_memory=False);d.columns=[' '.join(c.split()) for c in d.columns]
        if len(d)<10:continue
        o.append(d)
    d=pd.concat(o);d['date']=pd.to_datetime(d['Local Date']);d['h']=pd.to_datetime(d.iloc[:,1]).dt.hour
    return d
def hr(d,c): return d.groupby(['date','h'])[c].mean()
P={'ERCOT':('ercot_lmp_da_hr_hubs_*','ercot_lmp_rt_15min_hubs_*',['North LMP','Houston LMP','South LMP','West LMP']),
'PJM':('pjm_lmp_da_hr_hubs_*','pjm_lmp_rt_hr_hubs_*',['Western Hub LMP','Eastern Hub LMP','Dominion Hub LMP','North Illinois Hub LMP','American Electric Power Co., Inc - Dayton LMP','New Jersey Hub LMP']),
'NYISO':('nyiso_lmp_da_hr_zones_*','nyiso_lmp_rt_hr_zones_*',['J - New York City LMP','C - Central LMP','K - Long Island LMP','A - West LMP','G - Hudson Valley LMP']),
'ISONE':('isone_lmp_da_hr_hubs_*','isone_lmp_rt_hr_hubs_*',['Internal Hub LMP']),
'MISO':('miso_lmp_da_hr_hubs_*','miso_lmp_rt_hr_hubs_*',['Indiana Hub LMP','Minnesota Hub LMP','Michigan Hub LMP','Illinois Hub LMP','Louisiana Hub LMP','Arkansas Hub LMP','Texas Hub LMP']),
'SPP':('spp_lmp_da_hr_hubs_*','spp_lmp_rt_5min_hubs_*',['South Hub LMP','North Hub LMP']),
'CAISO':('caiso_lmp_da_hr_zones_*','caiso_lmp_rt_15min_zones_*',['SP-15 LMP','NP-15 LMP'])}
out={}
for m,(a,b,c) in P.items():
    x=rd(a);y=rd(b);c=[k for k in c if k in x and k in y]
    X=hr(x,c);Y=hr(y,c);j=pd.concat({'da':X,'rt':Y},axis=1).sort_index().loc['2020-10-17':'2025-06-23'];out[m]=j
    print(m,c,len(j),j.dropna().shape,j['da'].iloc[:,0].mean().round(1),j['rt'].iloc[:,0].mean().round(1),flush=True)
pd.to_pickle(out,'/tmp/us/prices.pkl')
# operator load + forecast
L={}
for m in('pjm','ercot','isone','miso','spp','caiso'):
    o=[]
    for f in sorted(glob.glob(f'/tmp/us/lmp/{m}_load-temp_hr_*.csv')):
        d=pd.read_csv(f,skiprows=3,low_memory=False);n=[' '.join(c.split()) for c in d.columns]
        if 'Forecast' not in n[6]:continue
        e=pd.DataFrame({'date':pd.to_datetime(d['Local Date']),'h':pd.to_datetime(d.iloc[:,1]).dt.hour,'act':d.iloc[:,5],'fc':d.iloc[:,6]});o.append(e)
    e=pd.concat(o).groupby(['date','h'])[['act','fc']].mean();e=e.where(e>1000);L[m.upper()]=e
    r=(e.act-e.fc);print(m,len(e),'MAPE',round((r.abs()/e.act).mean()*100,2),'na',e.isna().mean().round(3).to_dict(),flush=True)
pd.to_pickle(L,'/tmp/us/load.pkl')
# EIA-930
BA={'ERCO':'ERCOT','PJM':'PJM','NYIS':'NYISO','ISNE':'ISONE','MISO':'MISO','SWPP':'SPP','CISO':'CAISO'}
o=[]
def one(f):
    d=pd.read_csv(f,low_memory=False,thousands=',');d=d[d['Balancing Authority'].isin(BA)]
    g=lambda k:next((d[c] for c in (f'Net Generation (MW) from {k} (Adjusted)',f'Net Generation (MW) from {k}') if c in d),np.nan)
    e=pd.DataFrame({'m':d['Balancing Authority'].map(BA),'date':pd.to_datetime(d['Data Date']),'h':d['Hour Number'].astype(int)-1,'demand':d['Demand (MW) (Adjusted)'],'dfc':d['Demand Forecast (MW)'],'gas':g('Natural Gas'),'wind':g('Wind'),'solar':g('Solar'),'coal':g('Coal'),'nuc':g('Nuclear')})
    # solar/wind column names changed when storage was split out
    for k in('Solar','Wind'):
        if e[k.lower()].isna().mean()>.9:
            c=[c for c in d if f'from {k} ' in c and 'Adjusted' in c]; e[k.lower()]=d[c].sum(axis=1,min_count=1)
    for k in e.columns[3:]: e[k]=pd.to_numeric(e[k],errors='coerce')
    return e
from concurrent.futures import ProcessPoolExecutor
with ProcessPoolExecutor(2) as x: o=list(x.map(one,sorted(glob.glob('/tmp/us/eia930/*.csv'))))
E=pd.concat(o);E=E[E.date>='2020-10-01'].groupby(['m','date','h']).mean();E.to_parquet('/tmp/us/eia930.parquet')
print(E.groupby([E.index.get_level_values(0),E.index.get_level_values(1).year])[['demand','gas','wind','solar']].mean().round(0).to_string())
