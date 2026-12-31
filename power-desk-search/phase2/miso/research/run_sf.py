# rebuilt gaps and constraint-based node forecasts, 2016-2024
import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from sf import *
z=np.load(R+'idx.npz'); days=pd.DatetimeIndex(z['dates']); T,N=len(days),len(z['nodes']); dac=np.load(R+'dac.npy',mmap_mode='r'); dal=np.load(R+'dal.npy',mmap_mode='r'); sp=np.load(R+'sp.npy',mmap_mode='r')
K=len(pd.read_parquet(O+'keys_new.parquet')); a=dense(pd.read_parquet(O+'mu_da_new.parquet'),T); r=dense(pd.read_parquet(O+'mu_rt_new.parquet'),T)
c=pd.read_parquet(O+'cpred_new.parquet'); q=np.lib.format.open_memmap(O+'q_new.npy','w+','float32',(T,N,4)); q[:]=np.nan; ct=np.searchsorted(c.t.values,np.arange(T+1)); ck,cp=c.k.values,c.p.values
def cb(t,S):
    s=slice(ct[t],ct[t+1])
    if s.stop>s.start: k=ck[s].reshape(-1,4)[:,0]; p=cp[s].reshape(-1,4); x=S[k].T@p; q[t]=x-x.mean(0)
t0=time.time(); rec,st,S=main(a,r,lambda i:np.asarray(dac[i]).T,lambda i:(np.asarray(dac[i])+np.asarray(dal[i])-np.asarray(sp[i])).T,T,N,K,lam=1e5,win=60,rwin=60,step=2,cb=cb)
np.save(O+'rec_new.npy',rec); q.flush(); st['y']=days[st.t].year; w=st.groupby('y')[['da','dae','rt','rte']].apply(lambda d:pd.Series({'da':(1-d.dae/d.da).median(),'rt':(1-d.rte/d.rt).median()})); print(w.round(3).to_string(),round(time.time()-t0))
b=np.load(R+'b_sp.npy',mmap_mode='r')
for y in range(2016,2025):
    m=np.where(days.year==y)[0][::3]; A=np.asarray(b[m]); o=[y]
    for B in(rec[m],np.asarray(q[m])):
        f=np.isfinite(A)&np.isfinite(B); G=np.where(f,A,0); H=np.where(f,B,0); G=np.clip(G-G.mean(1,keepdims=True),-50,50); H=np.clip(H-H.mean(1,keepdims=True),-50,50); d=(H*H).sum(); o+=[round(float((G*H).sum()/np.sqrt((G*G).sum()*d+1e-9)),3),round(float((G*H).sum()/(d+1e-9)),2)]
    print(o,flush=True)
