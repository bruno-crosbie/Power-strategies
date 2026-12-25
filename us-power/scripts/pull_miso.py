"""MISO hub day-ahead (ex-post) and final real-time prices, daily public files."""
import requests,pandas as pd,sys,time,io
from concurrent.futures import ThreadPoolExecutor
def one(a):
    k,d=a;u=f'https://docs.misoenergy.org/marketreports/{d:%Y%m%d}_{k}.csv'
    for i in range(4):
        try:
            r=requests.get(u,timeout=60)
            if r.status_code==200:
                o=[l.split(',') for l in r.text.splitlines() if ',Hub,LMP,' in l]
                return [(d,k[:2],c[0],h,float(c[3+h])) for c in o for h in range(24)]
            if r.status_code==404:return []
        except Exception:pass
        time.sleep(2**i)
    print('fail',u,flush=True);return []
if __name__=='__main__':
    ds=pd.date_range(sys.argv[1],sys.argv[2])
    with ThreadPoolExecutor(6) as x:r=sum(x.map(one,[(k,d) for d in ds for k in('da_expost_lmp','rt_lmp_final')]),[])
    pd.DataFrame(r,columns=['date','k','hub','h','p']).to_parquet(sys.argv[3]);print(sys.argv[3],len(r))
