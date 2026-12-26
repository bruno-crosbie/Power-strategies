# older months -> the frozen module's day files. No profit is computed.
import sys,os,glob,numpy as np,pandas as pd,warnings; warnings.filterwarnings('ignore')
O='/home/user/desk/phase2/miso/'; D=O+'ddold/days/'; os.makedirs(D,exist_ok=True); BL=[np.r_[0:6,23],np.r_[6:11],np.r_[11:17],np.r_[17:23]]; n=0
for f in sorted(glob.glob(O+'px/20*.npz')):
    m=int(f[-10:-4])
    if m<200912 or m>201512: continue
    z=np.load(f,allow_pickle=True); nd=z['nodes'].astype(str); bk=lambda x:np.stack([x[...,h].astype('float32').mean(-1) for h in BL],-1); dc,rc,sp=bk(z['dc']),bk(z['rc']),z['sp']
    for i,d in enumerate(z['days'].astype(str)):
        ok=np.isfinite(sp[i]).any(1); np.savez(D+d+'.npz',nodes=nd[ok],sp=sp[i][ok],dac=dc[i][ok],dal=(rc[i]+sp[i]-dc[i])[ok]); n+=1
for f in glob.glob('/home/user/desk/miso/data/days/201[67]*.npz'):
    t=D+os.path.basename(f)
    if not os.path.exists(t): os.symlink(f,t)
print(n,len(os.listdir(D)))
