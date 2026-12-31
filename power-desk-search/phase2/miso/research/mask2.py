import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from mask import *
E,V,hv=evidence(); D,hr=reports(); f=np.isfinite(np.asarray(sp[:,:,0])); S=estimate(E); R_=D.mean(2)>=.5; m=hr&hv
SZ=np.zeros((T,N),'int16')
for q in sorted(glob.glob(O+'bids/2024*_ev.npz')):
    z=np.load(q); i=dates.get_indexer(pd.to_datetime(z['days'].astype(str))); j=ni.get_indexer(z['nodes']); b=j>=0; SZ[np.ix_(i,j[b])]=z['size'][:,b]
x=m[:,None]&f&R_&(S==0); up=(E>0).any(2); no=(E==0).all(2)
print('dead but marked live',x.sum(),'cleared, twin price',(x&up&(SZ>1)).sum(),'cleared, own price',(x&up&(SZ<=1)).sum(),'no evidence that day',(x&no).sum(),'of which twin',(x&no&(SZ>1)).sum())
# length of a dead node's run up to that day in the reports
run=np.zeros((T,N),'int16')
for t in range(1,T): run[t]=np.where(R_[t],run[t-1]+1,0)
for a,b in((1,1),(2,3),(4,10),(11,400)): y=m[:,None]&f&R_&(run>=a)&(run<=b); print('dead day',a,b,'node-days',y.sum(),'found by bids',round((S[y]==1).mean(),2))
