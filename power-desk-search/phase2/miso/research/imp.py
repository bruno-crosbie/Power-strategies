# own day-ahead price impact, first audit's method on the saved bid aggregates: only other traders' virtual orders within $5 of the price respond,
# the binding set is the energy balance plus the leading patterns of that block's hourly congestion.
import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from tr import *
dacH=np.load(R+'dac.npy',mmap_mode='r'); _c={}
def mon(s):
    if s not in _c:
        _c.clear(); z=np.load(O+f'bids/{s}_cls.npz',allow_pickle=True); a=pd.read_parquet(O+f'bids/{s}_agg.parquet'); a=a[a.c>=0]; _c[s]=(z['days'],z['nodes'].astype(str),z['cls'],a.groupby(['d','c','b'])[['n2','n5','n10','clr']].sum())
    return _c[s]
def day(W,t,mult=(1.,)):
    """W (N,4) MW filled. returns rows per block: gross MW, impact $/h at each multiple for n5, and n2 n10 at size 1"""
    d=int(dates[t].strftime('%Y%m%d')); days,nd,cls,a=mon(str(d)[:6]); i=np.where(days==d)[0]
    if not len(i) or not np.abs(W).any(): return []
    c=cls[i[0]]; j=ni.get_indexer(nd); k=(c>=0)&(j>=0); cl=np.full(N,-1); cl[j[k]]=c[k]; use=np.where(cl>=0)[0]; n=cl.max()+1; A=a.xs(d,level='d'); X=np.asarray(dacH[t]); rep=np.full(n,-1); rep[cl[use]]=use; rr=np.where(rep>=0)[0]; C=np.zeros((n,24)); C[rr]=np.nan_to_num(X[rep[rr]]); o=[]
    for b in range(4):
        q=np.zeros(n); np.add.at(q,cl[use],W[use,b]); g=np.abs(q).sum()
        if g==0: continue
        Cb=C[:,blk==b]; Cb=Cb-Cb.mean(0); U,sv,_=np.linalg.svd(Cb,full_matrices=False); kk=int((sv>.01*sv[0]).sum()) if sv[0]>0 else 0; S_=np.vstack([np.ones(n),U[:,:kk].T*np.sqrt(n)]); v=S_@q; r=dict(d=d,b=b,gmw=g)
        try: Ab=A.xs(b,level='b')
        except KeyError: continue
        for w in('n2','n5','n10'):
            D=np.zeros(n); D[Ab.index.values]=Ab[w].values; G=(S_*D)@S_.T; G+=np.eye(len(G))*1e-9*np.trace(G); r[w]=float(v@np.linalg.solve(G,v))
        dn=np.zeros(n); dn[Ab.index.values]=Ab['clr'].values; r['own_share']=float((np.abs(q)*np.abs(q)/np.maximum(np.abs(q)+dn,1e-9)).sum()/g); r['mw_other_gt5']=float(np.abs(q)[dn>5].sum()/g); o.append(r)
    return o
def run(P,W,ys,step=10):
    i=idxs(ys); R_=[r for u in range(3,len(i),step) for r in day(W[u]*P.fill[i[u]],i[u])]; r=pd.DataFrame(R_); w=S.HRS[r.b.values]; m=(r.gmw*w).sum()
    return r,{k:round(float((r[k]*w).sum()/m),4) for k in('n2','n5','n10')},{k:round(float((r[k]*r.gmw*w).sum()/m),3) for k in('own_share','mw_other_gt5')}
if __name__=='__main__':
    P=panel(); ys=[2018,2019,2020,2021]; nm=lambda x:S._norm(x.astype('float32')); A=nm(load('mask','A',ys).mean(0,dtype='float32')); F5=nm(load('follow5','A',ys).mean(0,dtype='float32')); q=nm(load('q','V',ys)); q5=nm(load('q_f5','V',ys)); V=nm(load('mask','V',ys))
    for n,x in(('A',A),('A+.5V (first-phase B)',A+.5*V),('A+.5q',A+.5*q),('f5: A+.5q',F5+.5*q5),('f5: A+1q',F5+q5)):
        d,W=ev(P,x,ys,n,log=False); r,im,sh=run(P,W,ys,20); k=im['n5']; print('   impact $/MWh',im,sh,'t after impact',round(desk.nw_t(d.gross-(.25+k)*d.mwh),2),'net k',round((d.gross-(.25+k)*d.mwh).sum()/1e3),flush=True)
