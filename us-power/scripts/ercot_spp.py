"""Hourly ERCOT North hub settlement prices, day-ahead and real-time (15-minute, averaged)."""
import pandas as pd,sys,zipfile,io
from concurrent.futures import ProcessPoolExecutor
def one(a):
    k,y=a;z=zipfile.ZipFile(f'/tmp/us/ercot/{k}LZHBSPP_{y}.zip');d=pd.concat(pd.read_excel(io.BytesIO(z.read(z.namelist()[0])),sheet_name=None,engine='calamine').values())
    d.columns=[c.strip() for c in d.columns];n=[c for c in d if c.startswith('Settlement Point') and 'Price' not in c and 'Type' not in c][0];p=[c for c in d if 'Price' in c][0]
    d=d[d[n]=='HB_NORTH'].copy();d['date']=pd.to_datetime(d['Delivery Date']);h=d['Hour Ending'].astype(str).str[:2].astype(int)-1 if 'Hour Ending' in d else d['Delivery Hour'].astype(int)-1
    return k,d.assign(h=h,p=d[p].astype(float)).groupby(['date','h']).p.mean()
if __name__=='__main__':
    ys=[int(v) for v in sys.argv[1].split(',')];cut=sys.argv[2];out=sys.argv[3]
    with ProcessPoolExecutor(4) as x:r=list(x.map(one,[(k,y) for k in('RTM','DAM') for y in ys]))
    d=pd.DataFrame({n:pd.concat([s for k,s in r if k==c]).sort_index() for c,n in(('DAM','da'),('RTM','rt'))});d=d[d.index.get_level_values(0)<=cut]
    d.to_parquet(out);print(d.shape,d.index[-1],d.isna().sum().to_dict())
