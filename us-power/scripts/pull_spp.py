"""SPP hub prices from the public monthly hourly files."""
import requests,pandas as pd,io,sys,time
from concurrent.futures import ThreadPoolExecutor
B='https://portal.spp.org/file-browser-api/download/'
def one(a):
    k,d=a;u={'rt':f'rtbm-lmp-by-location?path=/{d:%Y}/{d:%m}/RTBM-LMP-MONTHLY-SL-{d:%Y%m}.csv','da':f'da-lmp-by-settlement-location?path=/{d:%Y}/{d:%m}/DA-LMP-MONTHLY-SL-{d:%Y%m}.csv'}[k]
    for i in range(3):
        try:
            r=requests.get(B+u,timeout=100)
            if r.status_code!=200:print(k,d.date(),r.status_code,flush=True);return None
            x=pd.read_csv(io.StringIO(r.text),low_memory=False);x.columns=[c.strip() for c in x.columns];x=x[x['Settlement Location Name'].isin(['SPPNORTH_HUB','SPPSOUTH_HUB'])&(x['Price Type'].str.strip()=='LMP')];x['k']=k;return x
        except Exception as e:print(k,d.date(),e,flush=True);time.sleep(3)
if __name__=='__main__':
    with ThreadPoolExecutor(4) as x:r=[q for q in x.map(one,[(k,d) for d in pd.date_range(sys.argv[1],sys.argv[2],freq='MS') for k in('da','rt')]) if q is not None]
    d=pd.concat(r);d.to_parquet(sys.argv[3]);print(d.shape,list(d.columns)[:8])
