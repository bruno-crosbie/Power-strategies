from common2 import *
import io,zipfile
E.desk._unlocked=True
def genlmp(m):
    p=D+f'genlmp_{m:%Y%m}.parquet'
    if os.path.exists(p): return pd.read_parquet(p)
    b=E.desk.get(f'https://mis.nyiso.com/public/csv/damlbmp/{m:%Y%m}01damlbmp_gen_csv.zip'); z=zipfile.ZipFile(io.BytesIO(b)); 
    x=pd.concat([pd.read_csv(z.open(n)).iloc[:,[0,1,2,3]].set_axis(['ts','name','ptid','p'],axis=1) for n in z.namelist() if n.endswith('.csv')]); x['ts']=pd.to_datetime(x.ts); y=x.pivot_table(index='ts',columns='ptid',values='p',aggfunc='mean').astype('float32'); y.columns=y.columns.astype(str); y.to_parquet(p); return y
def match(m):
    L=genlmp(m); ts=pd.date_range(m,m+pd.offsets.MonthEnd(0)+pd.Timedelta('23h'),freq='h'); L=L.reindex(ts); P=L.to_numpy(float); nodes=L.columns
    g=pd.read_parquet(D+f'bids/gen_{m:%Y%m}.parquet'); g['ts']=g.ts.dt.tz_localize('UTC').dt.tz_convert('America/New_York').dt.tz_localize(None); g['i']=((g.ts-m)/pd.Timedelta('1h')).astype(int); g=g[(g.i>=0)&(g.i<len(ts))]
    ids=sorted(g.id.unique()); R=[]
    for gid in ids:
        q=g[g.id==gid].drop_duplicates('i'); O=q[[f'p{k}' for k in range(1,13)]].to_numpy(float); PP=P[q.i.to_numpy()]
        hit=(np.abs(PP[:,:,None]-O[:,None,:])<.006).any(2); near=(np.abs(PP[:,:,None]-O[:,None,:])<.106).any(2); c=hit.sum(0); e=near.sum(0)*.012/.212
        # count of exact matches beyond what near misses predict
        s=(c-e)/np.sqrt(np.maximum(e,1)); k=np.argsort(-s)[:3]; R.append(dict(id=gid,hours=len(q),mw=np.nanmax(q.ul),n1=nodes[k[0]],hit=c[k[0]],exp=e[k[0]],s1=s[k[0]],n2=nodes[k[1]],s2=s[k[1]],n3=nodes[k[2]],s3=s[k[2]]))
    return pd.DataFrame(R)
if __name__=='__main__':
    r=match(pd.Timestamp('2025-01-01')); r=r.sort_values('s1',ascending=False); print(r.head(60).round(1).to_string()); print((r.s1>5).mean(), r[r.s1>5].mw.sum(), r.mw.sum())
