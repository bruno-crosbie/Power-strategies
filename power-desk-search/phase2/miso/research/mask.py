# tradable-node mask. truth: MISO report where it exists, else an estimate from same-day public bids. known: what a trader could use at the deadline.
import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from h import *
def lastnz(e):   # most recent non-zero evidence and its age, along days
    v=np.zeros_like(e); a=np.full(e.shape,999,'int16'); 
    for t in range(len(e)):
        if t: v[t]=v[t-1]; a[t]=np.minimum(a[t-1]+1,999)
        k=e[t]!=0; v[t][k]=e[t][k]; a[t][k]=0
    return v,a
def estimate(E,near=30):
    """(T,N) state per node-day: 1 dead, 0 live, 2 no evidence. A day is dead when in-the-money offers failed in at least as many blocks as cleared."""
    up=(E>0).sum(2).astype('int8'); dn=(E<0).sum(2).astype('int8'); s=np.where(up+dn==0,0,np.where(dn>=up,-1,1)).astype('int8')
    v,a=lastnz(s); w,b=lastnz(s[::-1]); w,b=w[::-1],b[::-1]
    r=np.where(s!=0,s,np.where((a<=b)&(a<=near),v,np.where(b<=near,w,np.where(a<=near,v,0)))); return np.where(r==0,2,np.where(r<0,1,0)).astype('int8')
def recent(x,win=30,lag=3):  # any flag in the window ending lag days before delivery
    c=np.concatenate([np.zeros((1,)+x.shape[1:],'int32'),np.cumsum(x,0,dtype='int32')]); t=np.arange(len(x)); e=np.maximum(t-lag+1,0); return c[e]-c[np.maximum(e-win,0)]>0
if __name__=='__main__':
    E,V,hv=evidence(); D,hr=reports(); a=np.asarray(sp[:,:,0]); f=np.isfinite(a)
    S=estimate(E); R_=(D.mean(2)>=.5); m=hr&hv; g=f[m]; s=S[m][g]; r=R_[m][g]
    print('days with reports',m.sum(),'bid days',hv.sum()); print(pd.crosstab(np.array(['live','dead','no evidence'])[s],r))
    typ=np.broadcast_to(types,f.shape)[m][g]; print('no-evidence by type',pd.Series(typ[s==2]).value_counts().to_dict())
    for nm,x in(('failed offers only',s==1),('failed or no evidence',s>=1)): print(nm,'precision',round(r[x].mean(),3),'recall',round(x[r].mean(),3),'share flagged',round(x.mean(),4))
    # known-by-deadline versions against the day's report
    KR=recent(R_); K1=recent(S==1); K2=recent(S>=1); Ec=(E>0).any(2); K95=~recent(Ec,90,95)
    m2=m.copy(); m2[np.where(m)[0][:33]]=False; g=f[m2]; r=R_[m2][g]
    for nm,x in(('reports 30d to D-3',KR),('bid proxy 30d to D-3',K1),('bid proxy incl no evidence',K2),('nobody cleared in 90d to D-95',K95)):
        x=x[m2][g]; print(nm,'recall',round(x[r].mean(),3),'live nodes lost',round(x[~r].mean(),4),'agreement with report mask',round((x==KR[m2][g]).mean(),4))
