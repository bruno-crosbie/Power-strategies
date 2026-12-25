"""ERCOT hub prices for four hubs, long format."""
import pandas as pd,sys,zipfile,io
from concurrent.futures import ProcessPoolExecutor
H={'HB_NORTH':'North LMP','HB_HOUSTON':'Houston LMP','HB_SOUTH':'South LMP','HB_WEST':'West LMP'}
def one(a):
    k,y=a;z=zipfile.ZipFile(f'/tmp/us/ercot/{k}LZHBSPP_{y}.zip');d=pd.concat(pd.read_excel(io.BytesIO(z.read(z.namelist()[0])),sheet_name=None,engine='calamine').values());d.columns=[c.strip() for c in d.columns]
    n=[c for c in d if c.startswith('Settlement Point') and 'Price' not in c and 'Type' not in c][0];p=[c for c in d if 'Price' in c][0];d=d[d[n].isin(H)].copy();d['date']=pd.to_datetime(d['Delivery Date'])
    d['h']=d['Hour Ending'].astype(str).str[:2].astype(int)-1 if 'Hour Ending' in d else d['Delivery Hour'].astype(int)-1
    return k,d.assign(p=d[p].astype(float),hub=d[n].map(H)).groupby(['date','h','hub']).p.mean()
if __name__=='__main__':
    ys=range(int(sys.argv[1]),int(sys.argv[2])+1)
    with ProcessPoolExecutor(2) as x:r=list(x.map(one,[(k,y) for k in('RTM','DAM') for y in ys]))
    d=pd.DataFrame({n:pd.concat([s for k,s in r if k==c]) for c,n in(('DAM','da'),('RTM','rt'))}).dropna().reset_index();d['m']='ERCOT';d.to_parquet(sys.argv[3]);print(d.shape,d.date.min(),d.date.max())
