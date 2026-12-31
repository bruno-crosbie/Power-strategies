from common2 import *
import io; E.desk._unlocked=True
L=[]
for m in pd.date_range('2019-01-15','2026-11-15',freq='MS')+pd.Timedelta('14D'):
    b=E.desk.get(f'https://mis.nyiso.com/public/csv/ZonalUplift/{m:%Y%m}15zonaluplift.csv')
    if b is None: print('none',m); continue
    x=pd.read_csv(io.BytesIO(b)); x.columns=['d','ptid','zone','cat','amt']; L.append(x)
x=pd.concat(L); x['d']=pd.to_datetime(x.d); x.to_parquet('/home/user/desk/phase2/newyork/uplift.parquet'); x['y']=x.d.dt.year
print((x.groupby(['cat','y']).amt.sum().unstack()/1e6).round(2).to_string()); print(x.zone.unique())
