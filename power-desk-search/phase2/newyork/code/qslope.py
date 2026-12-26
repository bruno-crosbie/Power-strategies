"""Mean own-price slope of one zone's order against load-weighted offsets elsewhere, by zone, hour, season and weekend, from 2022-24 bids. $/MWh per MW. Used by V2."""
import warnings; warnings.filterwarnings('ignore')
from impact2 import *
D3=pd.date_range('2022-01-01','2024-12-31'); ph=np.nan_to_num(np.load(P2+'phys.npy')).reshape(-1,11,24)[IDX.get_indexer(D3)]; m=D3.month.to_numpy()%12//3; we=(D3.dayofweek>=5).astype(int); key=m*2+we; Q=np.zeros((8,11,24)); H_=[]
for z in range(11):
    tot=0
    for sg in(20.,-20.):
        L=ph.copy(); L[:,z]=0; v=-sg*L/np.maximum(L.sum(1,keepdims=True),1); v[:,z]=sg; dp,c,_,_=solve(pd.DataFrame(v.reshape(len(v),-1),index=D3),'middle'); tot=tot+(-(dp.transpose(0,2,1)*v).sum(1)/400)   # days x 24: cost / MW^2
    for k in range(8): Q[k,z]=(tot/2)[key==k].mean(0)
    print(Z[z],'per 50 MW',round(float((tot/2).mean()*50),2),'by season',(Q[::2,z].mean(1)*50).round(2),flush=True)
# smooth over neighbouring hours
Q=(np.roll(Q,1,2)+Q+np.roll(Q,-1,2))/3; np.save(P2+'qslope.npy',Q)
W=pd.read_parquet(P2+'w_fix.parquet')['2022':'2024']; k=solve(W,'middle')[1]; q=Q[key].reshape(len(D3),-1); print('ratio of true to separable cost, frozen orders 2022-24',round(k.sum()/(q*W.to_numpy()**2).sum(),3))
