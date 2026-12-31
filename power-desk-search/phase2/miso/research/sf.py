# Shift factors learned from published prices and shadow prices (rolling regression, pulled towards the last estimate), then used to rebuild
# recent price gaps from the constraint reports.
# For delivery day t (orders due 10:30 on t-1) known: day-ahead prices and constraints to t-1, real-time constraints to t-2, real-time final prices to t-7.
import numpy as np,pandas as pd,sys,time
CL=1.
O='/home/user/desk/phase2/miso/'; R='/home/user/desk/miso/pan/'
BL=[np.r_[0:6,23],np.r_[6:11],np.r_[11:17],np.r_[17:23]]
def dense(e,n):    # list per day of (keys, matrix 24 x k)
    e=e[(e.t>=0)&(e.t<n*24)]; d=e.t.values//24; h=e.t.values%24; o=np.argsort(d,kind='stable'); d,h,k,m=d[o],h[o],e.k.values[o],e.mu.values[o]; b=np.searchsorted(d,np.arange(n+1)); r=[]
    for i in range(n):
        s=slice(b[i],b[i+1]); u,j=np.unique(k[s],return_inverse=True); X=np.zeros((24,len(u)),'float32'); X[h[s],j]=m[s]; r.append((u,X))
    return r
def fit(S,parts,lam):
    """parts: list of (u, X 24 x k, Y 24 x N centred with nan as 0, mask of priced nodes, weight). One ridge step from S on the pooled hours"""
    us=np.unique(np.concatenate([p[0] for p in parts])) if parts else []
    if not len(us): return
    n=sum(len(p[1]) for p in parts); X=np.zeros((n,len(us)),'float32'); G=np.empty((n,S.shape[1]),'float32'); i=0
    for u,x,Y,f,w in parts:
        j=slice(i,i+len(x)); c=np.searchsorted(us,u); X[j,c]=x*w; e=Y-x@S[u]; e[:,~f]=0; G[j]=e*w; i+=len(x)
    A=X.T@X; A[np.diag_indices(len(us))]+=lam; S[us]=np.clip(S[us]+np.linalg.solve(A,X.T@G).astype("float32"),-CL,CL)
def prep(Y): f=np.isfinite(Y).all(0); Y=np.where(f,Y,0).astype('float32'); Y-=Y[:,f].mean(1,keepdims=True) if f.any() else 0; Y[:,~f]=0; return Y,f
def main(a,r,DA,RTc,T,N,K,lam=100.,win=45,rwin=45,rtw=.4,step=3,cb=None,fresh=4):
    """a, r: day-ahead and real-time constraints by day. DA(i), RTc(i): 24 x N congestion. Returns the rebuilt gap by block and fit statistics"""
    from collections import deque
    S=np.zeros((K,N),'float32'); rec=np.full((T,N,4),np.nan,'float32'); st=[]; qa=deque(maxlen=win); qr=deque(maxlen=rwin)
    for t in range(2,T):
        i=t-1; Y,f=prep(DA(i)); v=[t]
        if f.any():
            u,X=a[i]; p=X@S[u]; p-=p[:,f].mean(1,keepdims=True); v+=[(Y**2).sum(),((Y-p)[:,f]**2).sum()]; qa.append((u,X,Y,f,1.))
        else: v+=[0,0]
        i2=t-7
        if i2>=0:
            Y,f=prep(RTc(i2))
            if f.any() and len(r[i2][0]): u,X=r[i2]; p=X@S[u]; p-=p[:,f].mean(1,keepdims=True); v+=[(Y**2).sum(),((Y-p)[:,f]**2).sum()]; qr.append((u,X,Y,f,rtw))
            else: v+=[0,0]
        else: v+=[0,0]
        st.append(v)
        if t%step==0: fit(S,list(qa)+list(qr),lam)
        i=t-2; u,X=a[i]; g=X@S[u]; u,X=r[i]; g=g-X@S[u]; g-=g.mean(1,keepdims=True); rec[i]=np.stack([g[h].mean(0) for h in BL],-1)      # gap of day t-2 as it could be rebuilt at the deadline for day t
        if cb: cb(t,S)
    return rec,pd.DataFrame(st,columns=['t','da','dae','rt','rte']),S
