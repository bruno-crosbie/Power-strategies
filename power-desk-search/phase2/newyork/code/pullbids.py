import os,sys,io,zipfile,gc; os.environ['DESK_UNLOCK']='lead'
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
import pandas as pd,numpy as np
O='/home/user/desk/phase2/newyork/data/bids/'; os.makedirs(O,exist_ok=True)
def ts(s): return pd.to_datetime(s.str.strip().str[:18],format='%d%b%Y:%H:%M:%S')
def rd(k,m,use):
    b=desk.get(f'https://mis.nyiso.com/public/csv/biddata/{m:%Y%m}01biddata_{k}_csv.zip'); z=zipfile.ZipFile(io.BytesIO(b))
    with z.open(z.namelist()[0]) as f: h=[c.strip() for c in f.readline().decode('latin1').split(',')]
    seen={}; H=[]
    for c in h: seen[c]=seen.get(c,0)+1; H.append(c if seen[c]==1 else f'{c}.{seen[c]}')
    idx=[i for i,c in enumerate(H) if use(c)]
    return pd.read_csv(z.open(z.namelist()[0]),skipinitialspace=True,encoding='latin1',header=0,names=H,usecols=idx,low_memory=False,on_bad_lines='skip')
num=lambda x:pd.to_numeric(x,errors='coerce').astype('float32')
for m in pd.date_range(sys.argv[1],sys.argv[2],freq='MS')[::-1]:
    if os.path.exists(O+f'tran_{m:%Y%m}.parquet'): continue
    try:
        x=rd('loadbids',m,lambda c:not c.startswith('Interr')); x['ts']=ts(x['Date Time']); y=pd.DataFrame(dict(ts=x.ts,id=x['Masked Sink ID'].astype('int64'),bidder=x['Masked Bidder ID'].astype('int64'),fc=num(x['Forecast MW']),fx=num(x['Fixed MW'])))
        for i in (1,2,3): y[f'm{i}']=num(x[f'Price cap {i} MW']); y[f'p{i}']=num(x[f'Price cap {i} dollar'])
        y=y[y.m1.notna()|y.fx.notna()]; y.to_parquet(O+f'load_{m:%Y%m}.parquet',index=False)
        x=rd('genbids',m,lambda c:c.startswith('Dispatch') or c in('Masked Gen ID','Date Time','Market','Upper Oper Limit','On Dispatch','Bid SCHD Type Id','Fixed Min Gen MW','Fixed Min Gen Cost','Masked Bidder ID','Self Commit MW1'))
        x=x[x.Market.str.contains('DAM')]; y=pd.DataFrame(dict(ts=ts(x['Date Time']),id=x['Masked Gen ID'].astype('int64'),bidder=x['Masked Bidder ID'].astype('int64'),ty=num(x['Bid SCHD Type Id']),od=x['On Dispatch'].astype(str).str.strip(),ul=num(x['Upper Oper Limit']),mg=num(x['Fixed Min Gen MW']),mgc=num(x['Fixed Min Gen Cost']),sc=num(x['Self Commit MW1'])))
        for i in range(1,13): y[f'm{i}']=num(x[f'Dispatch MW{i}']); y[f'p{i}']=num(x[f'Dispatch $/MW{i}'])
        y.to_parquet(O+f'gen_{m:%Y%m}.parquet',index=False)
        x=rd('tranbids',m,lambda c:c.startswith('Dispatch') or c in('Masked Source ID','Masked Sink ID','Date Time','Market','Sending Control Area','Receiving Control Area','Bid Energy MW','Masked Bidder ID','Bid Schd Type ID'))
        x=x[x.Market.str.contains('DAM')]; y=pd.DataFrame(dict(ts=ts(x['Date Time']),src=x['Masked Source ID'],snk=x['Masked Sink ID'],fr=x['Sending Control Area'].astype(str).str.strip(' "'),to=x['Receiving Control Area'].astype(str).str.strip(' "'),ty=num(x['Bid Schd Type ID']),mw=num(x['Bid Energy MW']),bidder=x['Masked Bidder ID']))
        for i in range(1,12): y[f'm{i}']=num(x[f'Dispatch MW{i}']); y[f'p{i}']=num(x[f'Dispatch $/MW{i}'])
        y.to_parquet(O+f'tran_{m:%Y%m}.parquet',index=False); print(m.date(),len(y),flush=True)
    except Exception as e: print('ERR',m.date(),repr(e)[:300],flush=True)
    gc.collect()
print('done bids')
