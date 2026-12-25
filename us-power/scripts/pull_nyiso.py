"""NYISO zonal day-ahead and hourly real-time prices, monthly public zips."""
import requests,zipfile,io,pandas as pd,sys,time
from concurrent.futures import ThreadPoolExecutor
def one(a):
    k,d=a;u=f'https://mis.nyiso.com/public/csv/{k}/{d:%Y%m}01{k}_zone_csv.zip'
    for i in range(4):
        try:
            r=requests.get(u,timeout=60)
            if r.status_code==200:
                z=zipfile.ZipFile(io.BytesIO(r.content));x=pd.concat(pd.read_csv(z.open(n)) for n in z.namelist())
                x=x.iloc[:,[0,1,3]];x.columns=['ts','zone','p'];x['ts']=pd.to_datetime(x.ts);x['k']='da' if k=='damlbmp' else 'rt';return x
            if r.status_code==404:return None
        except Exception as e:err=e
        time.sleep(2**i)
    print('fail',u,flush=True)
if __name__=='__main__':
    ms=pd.date_range(sys.argv[1],sys.argv[2],freq='MS')
    with ThreadPoolExecutor(5) as x:r=[q for q in x.map(one,[(k,d) for d in ms for k in('damlbmp','rtlbmp')]) if q is not None]
    pd.concat(r).to_parquet(sys.argv[3]);print(sys.argv[3],len(r),2*len(ms))
