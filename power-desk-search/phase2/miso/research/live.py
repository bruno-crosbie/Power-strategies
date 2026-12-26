# node-block evidence from public bids: +1 others' virtuals cleared there, -1 in-the-money virtuals offered and none cleared, 0 no evidence. Saved per month as int8 (days, nodes, 4)
import numpy as np,pandas as pd,glob,sys,os
O='/home/user/desk/phase2/miso/'
def month(s,force=False):
    out=O+f'bids/{s}_ev.npz'
    if os.path.exists(out) and not force: return
    z=np.load(O+f'bids/{s}_cls.npz',allow_pickle=True); a=pd.read_parquet(O+f'bids/{s}_agg.parquet'); a=a[a.c>=0]; days=z['days']; c=z['cls']; n=c.max()+1; g=a.groupby(['d','c','b'])[['clr','itm']+(['n5'] if 'n5' in a else [])].sum().reset_index() if 'itm' in a else a.groupby(['d','c','b'])[['clr']].sum().reset_index().assign(itm=0.)
    E=np.zeros((len(days),n+2,4),'int8'); V=np.zeros((len(days),n+2,4),'float32'); i=np.searchsorted(days,g.d); E[i,g.c,g.b]=np.where(g.clr>0,1,np.where(g.itm>1,-1,0)); V[i,g.c,g.b]=g.clr
    r=np.arange(len(days))[:,None]; e=E[r,c]; v=V[r,c]; e[c<0]=0; v[c<0]=0
    sz=np.stack([np.bincount(np.where(q<0,n,q),minlength=n+1)[np.where(q<0,n,q)] for q in c]).astype('int16')
    np.savez_compressed(out,days=days,nodes=z['nodes'].astype(str),ev=e,vol=v.astype('float16'),size=sz)
if __name__=='__main__':
    for f in sorted(glob.glob(O+'bids/*_agg.parquet')): month(os.path.basename(f)[:6])
