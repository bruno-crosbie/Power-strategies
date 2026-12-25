"""CAISO trading-hub day-ahead and 15-minute real-time prices from OASIS. One request every six seconds."""
import requests,zipfile,io,pandas as pd,sys,time
o=[];s=pd.Timestamp(sys.argv[1],tz='America/Los_Angeles');end=pd.Timestamp(sys.argv[2],tz='America/Los_Angeles')
Q={'da':('PRC_LMP','12','DAM'),'rt':('PRC_RTPD_LMP','3','RTPD')}
while s<end:
    e=min(s+pd.DateOffset(days=28),end)
    for k,(q,v,mr) in Q.items():
        f=lambda t:t.tz_convert('UTC').strftime('%Y%m%dT%H:%M-0000')
        for i in range(6):
            time.sleep(6)
            try:
                r=requests.get('https://oasis.caiso.com/oasisapi/SingleZip',params=dict(resultformat=6,queryname=q,version=v,startdatetime=f(s),enddatetime=f(e),market_run_id=mr,node='TH_SP15_GEN-APND,TH_NP15_GEN-APND'),timeout=120)
                z=zipfile.ZipFile(io.BytesIO(r.content));n=z.namelist()[0]
                if n.endswith('csv'):
                    x=pd.read_csv(z.open(n));x=x[x.LMP_TYPE=='LMP'];c=[c for c in x if c in('MW','PRC','VALUE')][0];o.append(pd.DataFrame({'k':k,'ts':x.INTERVALSTARTTIME_GMT,'node':x.NODE,'p':x[c]}));break
                print(k,s.date(),z.read(n)[:600] if i==0 else '',flush=True)
            except Exception as ex:print(k,s.date(),r.status_code,ex,flush=True)
            time.sleep(10)
    s=e
pd.concat(o).to_parquet(sys.argv[3]);print('done',len(o))
