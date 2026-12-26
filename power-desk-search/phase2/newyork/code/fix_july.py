from common2 import *
import io,zipfile; E.desk._unlocked=True; desk=E.desk
b=desk.get('https://mis.nyiso.com/public/csv/realtime/20260701realtime_zone_csv.zip'); z=zipfile.ZipFile(io.BytesIO(b))
x=pd.concat([pd.read_csv(z.open(n)) for n in z.namelist()]); x.columns=['ts','zone','ptid','p','loss','cong']; x['ts']=pd.to_datetime(x.ts); x=x[x.zone.isin(Z)].drop_duplicates(['ts','zone']).sort_values(['zone','ts'])
x['dur']=x.groupby('zone').ts.diff().dt.total_seconds().fillna(300).clip(0,900)
x['hr']=(x.ts-pd.Timedelta(seconds=1)).dt.floor('h')
for c in('p','loss','cong'): x[c]=x[c]*x.dur
g=x.groupby(['hr','zone'])[['p','loss','cong','dur']].sum(); g=g[['p','loss','cong']].div(g.dur,axis=0).reset_index(); g=g[g.hr>='2026-07-01']
o=pd.read_parquet(D+'rt/202607.parquet').rename(columns={'ts':'hr'}); m=g.merge(o,on=['hr','zone'],suffixes=('','_o')); e=(m.p-m.p_o); print('check against hourly file, rows',len(m),'mean abs error',e.abs().mean().round(4),'p99',e.abs().quantile(.99).round(3),'max',e.abs().max()); print((m.cong-m.cong_o).abs().mean())
have=set(o.hr.dt.normalize()); g=g[~g.hr.dt.normalize().isin(have)]; print('days added',g.hr.dt.normalize().nunique(),len(g)/11/24)
g['ts']=g.hr; g[['ts','zone','p','loss','cong']].astype({'p':'float32','loss':'float32','cong':'float32'}).to_parquet('/home/user/desk/phase2/newyork/july26.parquet')
# completed copy of the first-phase directory by links, with one file replaced
import shutil; T='/home/user/desk/phase2/newyork/final_fix'; os.makedirs(T,exist_ok=True)
for f in os.listdir(E.D1):
    if not os.path.lexists(T+'/'+f) : os.symlink(E.D1+'/'+f,T+'/'+f)
r=pd.read_parquet(E.D1+'/rtlbmp_202607.parquet'); print(r.head(2)); a=g[['ts','zone','p']].copy(); a['file']=a.ts.dt.strftime('%Y%m%d'); os.unlink(T+'/rtlbmp_202607.parquet'); pd.concat([r,a[r.columns]]).sort_values(['ts','zone']).to_parquet(T+'/rtlbmp_202607.parquet')
