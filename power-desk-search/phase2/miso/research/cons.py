# binding constraints, day-ahead (hourly shadow price) and real-time (5-minute, preliminary) -> one parquet a month
import sys,os,io,zipfile,calendar,re,numpy as np,pandas as pd
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
from concurrent.futures import ThreadPoolExecutor
B='https://docs.misoenergy.org/marketreports/'; O='/home/user/desk/phase2/miso/cons/'
def rd(b,k):
    x=pd.read_excel(io.BytesIO(b),header=None,sheet_name=None); fr=[]; md=None; col=None
    for s in x.values():
        if s.empty: continue
        if md is None:
            for v in map(str,s.iloc[:6].values.ravel()):
                m=re.search(r'Market Date:?\s*(\d+/\d+/\d+|\d{4}-\d\d-\d\d)',v)
                if m: md=pd.Timestamp(m.group(1)); break
        h=[i for i in range(min(8,len(s))) if any('Shadow' in str(v) for v in s.iloc[i])]
        if h: col=[str(v) for v in s.iloc[h[0]]]; s=s.iloc[h[0]+1:]
        if col is None: continue
        f=lambda p,s=s:next((i for i,c in enumerate(col) if re.search(p,c,re.I)),None)
        ii=[f(r'Constraint.?ID'),f(r'Constraint.Name'),f(r'Branch'),f(r'Contingency'),f(r'Hour'),f(r'Shadow')]
        y=pd.DataFrame({n:(s.iloc[:,i] if i is not None and i<s.shape[1] else np.nan) for n,i in zip(('cid','name','branch','cont','hr','mu'),ii)}); fr.append(y)
    d=pd.concat(fr); d['mu']=pd.to_numeric(d.mu,errors='coerce'); d=d[d.mu.notna()&d.hr.notna()]
    h=d.hr.map(str).str.strip()
    if k=='rt': d['h']=h.str.extract(r'(\d+):')[0].astype(float); d['n']=1/12.
    else: d['h']=pd.to_numeric(h.str.extract(r'(\d+)')[0],errors='coerce')-1; d['n']=1.
    d=d[d.h.between(0,23)]; d['h']=d.h.astype('int8')
    for c in('name','branch','cont'): d[c]=d[c].map(str).str.strip().str.replace(r'\s+',' ',regex=True)
    d['cid']=pd.to_numeric(d.cid,errors='coerce').fillna(-1).astype('int64'); d['mu']*=d.n
    d=d.groupby(['cid','name','branch','cont','h'],as_index=False).agg(mu=('mu','sum'),n=('n','sum')); d.insert(0,'date',md); return d
def month(y,m,k):
    out=f'{O}{k}_{y}{m:02d}.parquet'
    if os.path.exists(out): return
    bad=0; files={}
    if y<2023:
        b=desk.get(f'{B}{y}{m:02d}_{k}_bc_xls.zip')
        if b is None: print('none',y,m,k,flush=True); return
        z=zipfile.ZipFile(io.BytesIO(b)); files={n[:8]:z.read(n) for n in z.namelist() if n[:8].isdigit()}
    else:
        last=calendar.monthrange(y,m)[1]; g=lambda d:(f'{y}{m:02d}{d:02d}',desk.get(f'{B}{y}{m:02d}{d:02d}_{k}_bc.xls'))
        with ThreadPoolExecutor(2) as ex: files={s:b for s,b in ex.map(g,range(1,last+1)) if b}
    fr=[]
    for s,b in sorted(files.items()):
        try: fr.append(rd(b,k))
        except Exception as e: bad+=1; print('bad',s,k,repr(e)[:100],flush=True)
    if fr: pd.concat(fr).to_parquet(out,index=False)
    print(k,y,m,len(files),'bad',bad,flush=True)
if __name__=='__main__':
    for y in range(int(sys.argv[1]),int(sys.argv[2])-1,-1):
        for m in range(1,13):
            for k in('da','rt'): 
                try: month(y,m,k)
                except Exception as e: print('ERR',y,m,k,repr(e)[:200],flush=True)
