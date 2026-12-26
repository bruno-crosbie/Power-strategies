# day-ahead cleared and real-time wind by region and hour, from the generation fuel mix files. Market date D is posted on D+1.
import sys,io,zipfile,numpy as np,pandas as pd,warnings; warnings.filterwarnings('ignore')
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
from concurrent.futures import ThreadPoolExecutor
B='https://docs.misoenergy.org/marketreports/'; O='/home/user/desk/phase2/miso/'
def one(b):
    o=[]
    for k,x in pd.read_excel(io.BytesIO(b),header=None,sheet_name=None).items():
        s=x.iloc[:8].fillna('').astype(object).map(str); r=[i for i in s.index if s.loc[i].str.contains('Coal').any()][0]; md=pd.to_datetime(next(s.iat[i,j+1] if 'Market Date' in s.iat[i,j] and len(s.iat[i,j])<16 else s.iat[i,j].split(':',1)[1] for i in s.index for j in range(s.shape[1]) if 'Market Date' in s.iat[i,j]))
        reg=x.iloc[r-1].ffill(); kind='da' if 'Day-Ahead' in ' '.join(s.values.ravel()) else 'rt'
        for c in range(x.shape[1]):
            if str(x.iat[r,c]).strip()=='Wind': o.append(pd.DataFrame(dict(d=md,kind=kind,reg=str(reg.iat[c]).strip(),h=np.arange(24),mw=pd.to_numeric(x.iloc[r+1:r+25,c],errors='coerce').values)))
    return pd.concat(o)
def g(p):
    y,m=p.year,p.month; fs=[]
    if y<2023:
        b=desk.get(f'{B}{y}{m:02d}_sr_gfm_xls.zip') or desk.get(f'{B}{y}{m:02d}_sr_gfm_xlsx.zip')
        if b is None: return p,None
        z=zipfile.ZipFile(io.BytesIO(b)); fs=[z.read(n) for n in z.namelist() if n[:8].isdigit()]
    else: fs=[b for d in pd.date_range(p.start_time,p.end_time.normalize()) if (b:=desk.get(f'{B}{d:%Y%m%d}_sr_gfm.xlsx') or desk.get(f'{B}{d:%Y%m%d}_sr_gfm.xls'))]
    o=[];bad=0
    for b in fs:
        try:o.append(one(b))
        except Exception as e: bad+=1; er=repr(e)
    print(p,len(fs),'bad',bad,er if bad else '',flush=True); return p,pd.concat(o) if o else None
if __name__=='__main__':
    with ThreadPoolExecutor(2) as ex: r=[x for _,x in ex.map(g,pd.period_range(sys.argv[1],sys.argv[2],freq='M')) if x is not None]
    x=pd.concat(r).drop_duplicates(['d','kind','reg','h']); x.to_parquet(O+f'wind_{sys.argv[1][:4]}.parquet',index=False); print(x.groupby([x.d.dt.year,'kind','reg']).mw.mean().unstack().round().to_string())
