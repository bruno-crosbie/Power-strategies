# dead-node flags and fills for 2011-10 to 2017-12 from public bids, same rule as the search years. No profit is computed.
import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from pan import *
fs=[f for f in sorted(glob.glob(O+'bids/*_ev.npz')) if 201106<=int(os.path.basename(f)[:6])<=201712]; Z=[np.load(f) for f in fs]; nd=np.array(sorted(set().union(*[set(z['nodes'].astype(str)) for z in Z]))); D=pd.date_range('2011-06-01','2017-12-31'); E=np.zeros((len(D),len(nd),4),'int8'); hv=np.zeros(len(D),bool); pr=np.zeros((len(D),len(nd)),bool)
for z in Z: i=D.get_indexer(pd.to_datetime(z['days'].astype(str))); j=np.searchsorted(nd,z['nodes'].astype(str)); E[np.ix_(i,j)]=z['ev']; hv[i]=True; pr[np.ix_(i,j)]=z['size']>0
flag=back(E)>=1; dead=estimate(E)>=1; flag[~hv]=False; dead[~hv]=False; en=np.full((len(D),4),np.nan,'float32'); k=dates.get_indexer(D); en[k>=0]=ESP[k[k>=0]]
np.savez_compressed(O+'ddold/status.npz',dates=D.values,nodes=nd,flag=flag,fill=np.repeat((~dead)[:,:,None],4,2).astype('float32'),energy=en)
y=D.year; print('months',len(fs),'days without bids',{int(q):int((~hv[y==q]).sum()) for q in set(y)}); print('dead share of priced node-days',{int(q):round(float(dead[y==q][pr[y==q]].mean()),3) for q in sorted(set(y))},'nodes',len(nd))
