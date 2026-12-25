import subprocess,pandas as pd,zipfile,time,os,glob
def ok(f):
    try: return zipfile.ZipFile(f).namelist()[0].endswith('.csv')
    except Exception: return False
starts=[]
for s in pd.date_range('2013-01-01','2026-12-01',freq='MS'):
    if ok(f'/tmp/w/ghg/{s:%Y%m}.zip'): continue
    m=s+pd.Timedelta(days=16); e=min(s+pd.offsets.MonthBegin(1),pd.Timestamp('2026-12-24'))
    if s<pd.Timestamp('2025-05-01') and s.days_in_month<31: starts.append((s,e,f'{s:%Y%m}'))
    else: starts+= [(s,m,f'{s:%Y%m}a'),(m,e,f'{s:%Y%m}b')]
for s,e,k in starts[::-1]:
    f=f'/tmp/w/ghg/{k}.zip'
    if ok(f): continue
    u=f'https://oasis.caiso.com/oasisapi/SingleZip?queryname=PRC_GHG_ALLOWANCE&version=1&startdatetime={s:%Y%m%d}T08:00-0000&enddatetime={e:%Y%m%d}T08:00-0000&resultformat=6'
    for t in range(4):
        r=subprocess.run(['curl','-sS','-L','-m','60','-o',f,'-w','%{http_code}',u],capture_output=True,text=True)
        if ok(f): break
        time.sleep(7)
    print(k,r.stdout,ok(f),flush=True); time.sleep(5.2)
print('DONE')
