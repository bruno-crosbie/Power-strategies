# constraint-level forecast of the day-ahead minus real-time shadow price, by block, refitted each year on the years before it
import numpy as np,pandas as pd,sys,lightgbm as lgb
O='/home/user/desk/phase2/miso/'; hb=np.array([7,5,6,6.],'float32'); blk=np.array([0]*6+[1]*5+[2]*6+[3]*6+[0])
W=(1,3,7,14,30)
def panel(tag,n,K):
    M={}
    for k in('da','rt'):
        e=pd.read_parquet(O+f'mu_{k}_{tag}.parquet'); d=e.t.values//24; b=blk[e.t.values%24]; m=np.zeros((n,K,4),'float32'); np.add.at(m,(d,e.k.values,b),e.mu.values/hb[b]); M[k]=m
    return M
def feats(M,t):
    """features for delivery day t. day-ahead to t-1, real-time and gap to t-2. Returns constraint numbers, X (n*4, f)"""
    a,r=M['da'],M['rt']; act=np.where((np.abs(a[max(0,t-30):t]).sum((0,2))+np.abs(r[max(0,t-30):t-1]).sum((0,2)))>0)[0]; F=[]
    A=a[max(0,t-30):t][:,act]; Rr=r[max(0,t-31):t-1][:,act]; G=a[max(0,t-31):t-1][:,act]-Rr
    for w in W: F+=[A[-w:].mean(0),Rr[-w:].mean(0),G[-w:].mean(0)]
    F+=[np.repeat(x.mean(1,keepdims=True),4,1) for x in(A[-1:].mean(0),A[-7:].mean(0),Rr[-1:].mean(0),Rr[-7:].mean(0))]
    F+=[(A[-7:]!=0).mean(0),(A!=0).mean(0),(Rr[-7:]!=0).mean(0),(Rr!=0).mean(0),G.std(0),np.broadcast_to(np.arange(4,dtype='float32'),F[0].shape)]
    return act,np.stack(F,-1).reshape(-1,len(F)).astype('float32')
P=dict(objective='regression',num_leaves=31,learning_rate=.05,min_data_in_leaf=500,feature_fraction=.6,bagging_fraction=.6,bagging_freq=1,lambda_l2=10,num_threads=1,verbose=-1,seed=1,deterministic=True,force_row_wise=True)
def main(tag,days,K,y0,years=3,clip=150.):
    n=len(days); M=panel(tag,n,K); X=[];Y=[];C=[];D=[]
    for t in range(32,n):
        c,x=feats(M,t); X.append(x); Y.append((M['da'][t][c]-M['rt'][t][c]).ravel()); C.append(np.repeat(c,4)); D.append(np.full(len(x),t,'int32'))
    X,Y,C,D=[np.concatenate(v) for v in(X,Y,C,D)]; p=np.full(len(Y),np.nan,'float32'); y=np.clip(Y,-clip,clip); yr=days.year.values[D]; print(X.shape,flush=True)
    for q in range(y0,days.year.max()+1):
        s=np.searchsorted(D,days.get_loc(pd.Timestamp(q,1,1))-1); o=np.searchsorted(D,days.get_loc(pd.Timestamp(q,1,1))-1-365*years); m=yr==q; g=lgb.train(P,lgb.Dataset(X[o:s],y[o:s]),250); p[m]=g.predict(X[m],num_threads=1)
        nz=p[m]!=0; print(q,'rows',s-o,'corr %.3f'%np.corrcoef(p[m],y[m])[0,1],'slope %.2f'%(np.cov(p[m],y[m])[0,1]/p[m].var()),'30-day mean corr %.3f'%np.corrcoef(X[m][:,14],y[m])[0,1],'7-day %.3f'%np.corrcoef(X[m][:,8],y[m])[0,1],flush=True)
    pd.DataFrame(dict(t=D,k=C.astype('int32'),b=np.tile(np.arange(4,dtype='int8'),len(D)//4),p=p)).dropna().to_parquet(O+f'cpred_{tag}.parquet',index=False)
if __name__=='__main__':
    K=len(pd.read_parquet(O+'keys_new.parquet')); main('new',pd.date_range('2016-01-01','2024-12-31'),K,2018)
