"""ISO-NE Internal Hub hourly prices from the public daily reports."""
import requests,pandas as pd,csv,sys,time
from concurrent.futures import ThreadPoolExecutor
U={'da':'https://www.iso-ne.com/static-transform/csv/histRpts/da-lmp/WW_DALMP_ISO_%s.csv','rt':'https://www.iso-ne.com/static-transform/csv/histRpts/rt-lmp/lmp_rt_final_%s.csv'}
def one(a):
    k,d=a
    for i in range(3):
        try:
            o=[];r=requests.get(U[k]%d.strftime('%Y%m%d'),timeout=30)
            if r.status_code==200:
                for l in r.text.splitlines():
                    if 'INTERNAL_HUB' in l:
                        c=next(csv.reader([l]));o.append((k,d,c[2],float(c[6])))
                return o
            if r.status_code==404:return []
        except Exception:pass
        time.sleep(2*(i+1))
    return []
if __name__=='__main__':
    ds=pd.date_range(sys.argv[1],sys.argv[2])
    with ThreadPoolExecutor(6) as x:r=sum(x.map(one,[(k,d) for d in ds for k in U]),[])
    pd.DataFrame(r,columns=['k','date','he','p']).to_parquet(sys.argv[3]);print(sys.argv[3],len(r),len(ds)*48)
