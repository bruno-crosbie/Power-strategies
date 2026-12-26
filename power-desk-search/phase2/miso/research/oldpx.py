# older price archives -> monthly npz: block averages of the full day-ahead minus real-time price, plus hourly congestion (float16). No profit is computed here.
import sys,os,io,zipfile,numpy as np,pandas as pd
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
B='https://docs.misoenergy.org/marketreports/'; O='/home/user/desk/phase2/miso/px/'; H=list(range(24))
BL=[np.r_[0:6,23],np.r_[6:11],np.r_[11:17],np.r_[17:23]]
def parse(b):
    L=b.decode('latin1').splitlines(); i=next(j for j,l in enumerate(L[:12]) if l.startswith('Node,Type')); hd=L[i].split(','); d=pd.read_csv(io.StringIO('\n'.join(L[i+1:])),header=None,low_memory=False)
    if hd[2].strip()!='Value': d.insert(2,'v','LMP')
    d=d.iloc[:,:27]; d.columns=['node','type','val']+H; d=d[d.val.notna()&d.node.notna()]; d['node']=d.node.astype(str).str.strip(); d['val']=d.val.astype(str).str.strip(); d[H]=d[H].apply(pd.to_numeric,errors='coerce'); o={}
    for v in('LMP','MCC','MLC'):
        x=d[d.val==v].drop_duplicates('node').set_index('node')
        if len(x): o[v]=x[H].astype('float32')
    return o,d.drop_duplicates('node').set_index('node').type.astype(str)
def month(y,m):
    out=f'{O}{y}{m:02d}.npz'
    if os.path.exists(out): return
    s=f'{y}{m:02d}'; R={}
    for k,c in(('da',['da_expost_lmp','da_lmp'] if (y,m)>=(2015,2) else ['da_lmp']),('rt',['rt_lmp_final'])):
        R[k]={}
        for f in c:
            b=desk.get(f'{B}{s}_{f}_csv.zip')
            if b is None: continue
            z=zipfile.ZipFile(io.BytesIO(b))
            for n in z.namelist():
                if n[:8].isdigit() and n[:8] not in R[k]:
                    try: R[k][n[:8]]=parse(z.read(n))
                    except Exception as e: print('bad',n,repr(e)[:100],flush=True)
    days=sorted(set(R['da'])&set(R['rt'])); nodes=sorted(set().union(*[set(R['da'][d][0]['LMP'].index)&set(R['rt'][d][0]['LMP'].index) for d in days])); N=len(nodes); T=len(days)
    typ=pd.concat([R['da'][d][1] for d in days]).groupby(level=0).first().reindex(nodes).fillna('').values.astype(str)
    sp=np.full((T,N,4),np.nan,'float32'); dl=np.full((T,N,24),np.nan,'float32'); dc=np.full((T,N,24),np.nan,'float16'); rc=dc.copy()
    for t,d in enumerate(days):
        a,r=R['da'][d][0],R['rt'][d][0]; A=a['LMP'].reindex(nodes).values; x=A-r['LMP'].reindex(nodes).values; dl[t]=A
        sp[t]=np.stack([np.nanmean(x[:,h],1) if len(h) else 0 for h in BL],1)
        if 'MCC' in a: dc[t]=a['MCC'].reindex(nodes).values
        if 'MCC' in r: rc[t]=r['MCC'].reindex(nodes).values
    np.savez_compressed(out+'.part.npz',days=np.array(days),nodes=np.array(nodes),types=typ,sp=sp,da=dl,dc=dc,rc=rc); os.replace(out+'.part.npz',out)
    print(s,'days',T,'nodes',N,'range da %.0f %.0f'%(np.nanmin(dl),np.nanmax(dl)),'missing',round(float(np.isnan(sp).mean()),3),'mcc',bool(np.isfinite(dc).any()),flush=True)
if __name__=='__main__':
    import warnings; warnings.filterwarnings('ignore')
    for y in range(int(sys.argv[1]),int(sys.argv[2])-1,-1):
        for m in range(12,0,-1):
            if (y,m)<(2005,4): continue
            try: month(y,m)
            except Exception as e: print('ERR',y,m,repr(e)[:200],flush=True)
