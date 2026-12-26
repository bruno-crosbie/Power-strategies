# books that need other data: python var2.py years name...  now=constraint rebuild of D-6..D-2; q=constraint forecast; wnow, wfut = wind miss
import sys,time; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from windf import *
ys=[int(y) for y in sys.argv[1].split(',')]; P=panel(); ok0=P.ok.copy()
def foll(x):
    v=np.nan_to_num(P.V.astype('float32').mean(2)); c=np.concatenate([np.zeros((1,N)),np.cumsum(v,0,dtype='float64')]); h=np.r_[0,np.cumsum(P.hv)]; t=np.arange(T); e=np.maximum(t-94,0); b=np.maximum(e-90,0); m=(c[e]-c[b])/np.maximum(h[e]-h[b],1)[:,None]; return ok0&((h[e]-h[b]<30)[:,None]|(m>=x))
for n in sys.argv[2:]:
    P.ok=foll(5) if n.endswith('_f5') else ok0&np.isin(types,['Hub','Loadzone','Interface']) if n.endswith('_hub') else ok0
    for y in ys:
        f=O+f'w/{n}_{"A" if n in("now","wnow","nowfast") else "V"}_{y}.npy'
        if os.path.exists(f): continue
        t0=time.time(); a=at(f'{y}-01-01'); b=at(f'{y}-12-31')+1
        if n=='now':
            g=np.zeros((T,N,4),'float32'); r=np.load(O+'rec_new.npy',mmap_mode='r'); s=slice(a-10,b); g[s]=np.nan_to_num(r[s]).clip(-100,100); W=np.stack([S._ensemble(P,a,b,members=[m],aug=g) for m in S.MEMBERS])
        elif n=='nowfast': g=np.zeros((T,N,4),'float32'); r=np.load(O+'rec_new.npy',mmap_mode='r'); s=slice(a-10,b); g[s]=np.nan_to_num(r[s]).clip(-100,100); W=np.stack([S._ensemble(P,a,b,members=[m],aug=g) for m in [(1,20,1e9,120),(1,30,1e9,120),(4,30,1e9,300)]])
        elif n[:2]=='q_' or n=='q': W=S._forecast_book(P,np.load(O+'q_new.npy',mmap_mode='r')[a:b].copy(),a,b)
        elif n in('wnow','wfut'):
            B,fut=build(P,a,b)
            if n=='wfut': W=S._forecast_book(P,fut,a,b)
            else:   # sensitivity of the first day of each month's fit would leak nothing: B[t] uses gaps to t-7; the rebuilt day i uses B[i-a+2], as known when day i+2 was ordered
                w=np.nan_to_num(miss()); g=np.zeros((T,N,4),'float32')
                for i in range(a-2,b-2): g[i]=B[i+2-a]*w[i][None]
                W=np.stack([S._ensemble(P,a,b,members=[m],aug=g) for m in S.MEMBERS])
        np.save(f,W.astype('float16')); print(n,y,round(time.time()-t0),flush=True)
