# public virtual bids -> per day: price class of every node, and per class x block the cleared, offered, in-the-money and near-the-money virtual MW; per participant net MW.
# A node is matched to a bid by the day-ahead price vector (cents). Nodes with the same price in every hour form one class.
import sys,os,io,zipfile,calendar,numpy as np,pandas as pd
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
sys.path.insert(1,'/home/user/desk/phase2/miso/src'); from oldpx import parse
B='https://docs.misoenergy.org/marketreports/'; O='/home/user/desk/phase2/miso/bids/'
blk=np.array([0]*6+[1]*5+[2]*6+[3]*6+[0],'int8'); hb=np.array([7,5,6,6.])
C=['Market Participant Code','Date/Time Beginning (EST)','MW','LMP','Type of Bid','Bid ID']; PM=[f'{k}{i}' for i in range(1,10) for k in('PRICE','MW')]
def rd(b):
    if b[:2]==b'PK': y=zipfile.ZipFile(io.BytesIO(b)); b=y.read(y.namelist()[0])
    if b[:3]==b'\xef\xbb\xbf': b=b[3:]
    b=b.replace(b'\xef\xbb\xbf',b''); hd=b[:b.index(b'\n')].decode().strip().rstrip(',').split(','); hd=[h.strip().lstrip('\xef\xbb\xbf') for h in hd]
    i=[j for j,h in enumerate(hd) if h in C or h in PM]
    d=pd.read_csv(io.BytesIO(b),skiprows=1,header=None,usecols=i,low_memory=False); d.columns=[hd[j] for j in sorted(i)]
    d['Type of Bid']=d['Type of Bid'].map(lambda v:v.strip() if isinstance(v,str) else v); return d[d['Type of Bid'].isin(['I','D'])]
def day(s,b,e):
    a,_=parse(e); x=a['LMP'].sort_index(); x=x[np.isfinite(x.values).all(1)]; nodes=x.index.values.astype(str); X=np.round(x.values.astype('float64')*100).astype('int64')
    u,cls=np.unique(X,axis=0,return_inverse=True); cls=cls.ravel()                      # class number of each node
    d=rd(b); h=pd.to_datetime(d['Date/Time Beginning (EST)'].str.slice(11,13),format='%H').dt.hour.values if False else d['Date/Time Beginning (EST)'].str.slice(11,13).astype(int).values
    bid,bi=np.unique(d['Bid ID'].values,return_inverse=True); L=np.full((len(bid),24),-10**9,'int64'); lm=pd.to_numeric(d.LMP,errors='coerce').values.astype('float64'); g=np.isfinite(lm); L[bi[g],h[g]]=np.round(lm[g]*100).astype('int64')
    M=L!=-10**9; pat=np.packbits(M,axis=1); bc=np.full(len(bid),-1)
    _,pi=np.unique(pat,axis=0,return_inverse=True); pi=pi.ravel()
    for p in np.unique(pi):
        r=np.where(pi==p)[0]; m=M[r[0]]
        if not m.any(): continue
        U=np.ascontiguousarray(u[:,m]); V=U.view([('',U.dtype)]*U.shape[1]).ravel(); W=np.ascontiguousarray(L[r][:,m]).view([('',U.dtype)]*U.shape[1]).ravel()
        uu,ix,ct=np.unique(V,return_index=True,return_counts=True); k=np.searchsorted(uu,W); k[k==len(uu)]=0; ok=(uu[k]==W)&(ct[k]==1); bc[r[ok]]=ix[k[ok]]
    c=bc[bi]; inc=(d['Type of Bid'].values=='I'); mw=pd.to_numeric(d.MW,errors='coerce').fillna(0).values; o=pd.DataFrame(dict(c=c.astype('int16'),b=blk[h],inc=inc,clr=mw))
    if 'PRICE1' in d:
        P=d[[f'PRICE{i}' for i in range(1,10)]].apply(pd.to_numeric,errors='coerce').values.astype('float64'); Q=d[[f'MW{i}' for i in range(1,10)]].apply(pd.to_numeric,errors='coerce').fillna(0).values.astype('float64'); l=lm[:,None]; one=np.isnan(P).all(1)
        o['off']=Q.sum(1); o['itm']=(np.where(inc[:,None],P<l-.5,P>l+.5)*Q).sum(1); G=np.abs(P-l)
        for w in(2,5,10): o[f'n{w}']=(Q*(G<=w)).sum(1)/(2*w)
    v=[k for k in o if k not in('c','b','inc')]; A=o.groupby(['c','b','inc'])[v].sum().reset_index(); A[v]=(A[v].values/hb[A.b.values][:,None]).astype('float32')   # average MW in the block
    o['pid']=d['Market Participant Code'].values; o['q']=np.where(inc,mw,-mw); K=o[(mw>0)].groupby(['pid','c','b']).q.sum().reset_index(); K['q']=(K.q/hb[K.b.values]).astype('float32')
    tot=mw.sum(); return nodes,cls.astype('int16'),A,K,dict(day=s,virt_mwh=tot,matched=mw[c>=0].sum()/max(tot,1),bids=len(bid),parts=d['Market Participant Code'].nunique(),inc_mwh=mw[inc].sum())
def month(y,m):
    s=f'{y}{m:02d}'; out=O+s
    if os.path.exists(out+'_agg.parquet'): return
    ex='da_exante_lmp' if (y,m)>=(2015,3) else 'da_lmp'; f=O+s+'.tmpzip'
    if y<2023:
        if not (desk.get(f'{B}{s}_bids_cb_zip.zip',f) or desk.get(f'{B}{s}_bids_cb_csv.zip',f)): print('none',s,flush=True); return
        z=zipfile.ZipFile(f); bz={n[:8]:n for n in z.namelist() if n[:8].isdigit()}; ez=zipfile.ZipFile(io.BytesIO(desk.get(f'{B}{s}_{ex}_csv.zip'))); en={n[:8]:n for n in ez.namelist() if n[:8].isdigit()}
        get=lambda k:(z.read(bz[k]),ez.read(en[k])); keys=sorted(set(bz)&set(en))
    else:
        get=lambda k:(desk.get(f'{B}{k}_bids_cb.zip'),desk.get(f'{B}{k}_da_exante_lmp.csv')); keys=[f'{s}{d:02d}' for d in range(1,calendar.monthrange(y,m)[1]+1)]
    A=[];K=[];S=[];N={};bad=0
    for k in keys:
        try: n,c,a,p,t=day(k,*get(k))
        except Exception as e: bad+=1; print('bad',k,repr(e)[:150],flush=True); continue
        for q in(a,p): q.insert(0,'d',int(k))
        A.append(a);K.append(p);S.append(t);N[k]=(n,c)
    nn=np.unique(np.concatenate([v[0] for v in N.values()])); cm=np.full((len(N),len(nn)),-2,'int16')
    for i,(n,c) in enumerate(N.values()): cm[i,np.searchsorted(nn,n)]=c
    np.savez_compressed(out+'_cls.npz',days=np.array([int(k) for k in N]),nodes=nn,cls=cm); pd.concat(K).to_parquet(out+'_pid.parquet',index=False,compression='zstd'); pd.DataFrame(S).to_csv(out+'_day.csv',index=False); pd.concat(A).to_parquet(out+'_agg.parquet',index=False,compression='zstd')
    if y<2023: os.remove(f)
    q=pd.DataFrame(S); print(s,len(S),'bad',bad,'virt MW',round(q.virt_mwh.mean()/24),'matched',round(q.matched.mean(),3),'parts',round(q.parts.mean()),flush=True)
if __name__=='__main__':
    a,b=int(sys.argv[1]),int(sys.argv[2]); r=pd.period_range(f'{min(a,b)//100}-{min(a,b)%100:02d}',f'{max(a,b)//100}-{max(a,b)%100:02d}',freq='M')
    for p in (r if a<=b else r[::-1]):
        try: month(p.year,p.month)
        except Exception as e: print('ERR',p,repr(e)[:300],flush=True)
