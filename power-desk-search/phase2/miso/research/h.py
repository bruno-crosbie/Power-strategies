# research harness, search years only (2016-2024)
import numpy as np,pandas as pd,os,sys,glob
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
O='/home/user/desk/phase2/miso/'; R='/home/user/desk/miso/pan/'; HRS=np.array([7,5,6,6],'float32'); blk=np.array([0]*6+[1]*5+[2]*6+[3]*6+[0])
_z=np.load(R+'idx.npz'); dates=pd.DatetimeIndex(_z['dates']); nodes=_z['nodes'].astype(str); types=_z['types'].astype(str); T,N=len(dates),len(nodes); ni=pd.Index(nodes)
sp=np.load(R+'b_sp.npy',mmap_mode='r'); mec=np.load(R+'mec.npy'); ESP=np.stack([(mec[:,:,0]-mec[:,:,1])[:,blk==b].mean(1) for b in range(4)],1)   # energy part of the gap
at=lambda s:dates.get_loc(pd.Timestamp(s))
def evidence():
    """(T,N,4) int8 from public bids: +1 cleared, -1 in the money and none cleared, 0 none; and cleared MW"""
    E=np.zeros((T,N,4),'int8'); V=np.zeros((T,N,4),'float16'); have=np.zeros(T,bool)
    for f in sorted(glob.glob(O+'bids/*_ev.npz')):
        z=np.load(f); i=dates.get_indexer(pd.to_datetime(z['days'].astype(str))); j=ni.get_indexer(z['nodes']); a,b=i>=0,j>=0
        if not a.any(): continue
        E[np.ix_(i[a],j[b])]=z['ev'][np.ix_(a,b)]; V[np.ix_(i[a],j[b])]=z['vol'][np.ix_(a,b)]; have[i[a]]=True
    return E,V,have
def reports():
    """(T,N,4) share of the block's hours listed dead by MISO; days with a report"""
    r=pd.read_parquet('/home/user/desk/audit/deadrep_y24.parquet'); d=r.t.dt.normalize(); have=np.isin(np.arange(T),dates.get_indexer(d.unique())); D=np.zeros((T,N,4),'float32'); j=ni.get_indexer(r.node.astype(str)); i=dates.get_indexer(d); b=blk[r.t.dt.hour.values]; k=(j>=0)&(i>=0); np.add.at(D,(i[k],j[k],b[k]),1); return np.minimum(D/HRS,1),have
