"""Cross-check of the bid-based slopes: how the day-ahead spread across an interface moves when bid load on one side changes from one day to the next (weather, not price), and when other traders' virtual MW change."""
import warnings; warnings.filterwarnings('ignore')
from impact2 import *
C=comp(); sh=lambda a:np.asarray(a,float).reshape(-1,11,24); da=sh(C['dap']); rt=sh(C['rtp']); ph=sh(np.load(P2+'phys.npy')); V=np.load(P2+'virt.npz'); nv=sh(V['vs'])-sh(V['vl']); yr=IDX.year.to_numpy(); mo=IDX.month.to_numpy(); dow=IDX.dayofweek.to_numpy()
ix={z:i for i,z in enumerate(Z)}; W5=[0,1,2,3,4]; E6=[5,6,7,8,9,10]
IF={'Central East':(W5,E6,'MHK VL','CAPITL'),'West to New York City':([0],[9],'WEST','N.Y.C.'),'New York City':(None,[9],'DUNWOD','N.Y.C.'),'Long Island':(None,[10],'DUNWOD','LONGIL'),'North':(None,[3],'MHK VL','NORTH'),'West':(None,[0],'CENTRL','WEST')}
def model(side_from,to,case,a,b):
    """bid-based mean slope of the same spread for 20 MW extra supply on one side and 20 MW less on the other, $/MWh per 50 MW"""
    i=(IDX>=a)&(IDX<=b); v=np.zeros((i.sum(),11,24)); r=[]
    fr=side_from if side_from is not None else [z for z in E6+W5 if z not in to]
    L=ph[i]; 
    for sg in(1,-1):
        v[:]=0
        for zs,s in((to,1),(fr,-1)):
            w=np.nan_to_num(L[:,zs]); w=w/np.maximum(w.sum(1,keepdims=True),1); v[:,zs]=20*sg*s*w
        dp,_,_,_=solve(pd.DataFrame(v.reshape(len(v),-1),index=IDX[i]),case); r.append(-sg*(dp[:,:,ix[q]]-dp[:,:,ix[p]])*2.5)
    return np.stack(r)
R=[]; per=[('2016-21','2016-01-01','2021-12-31'),('2022-24','2022-01-01','2024-12-31'),('2025-26','2025-01-01','2026-08-31')]
for n,(fr,to,p,q) in IF.items():
    y=da[:,ix[q]]-da[:,ix[p]]; g=y-(rt[:,ix[q]]-rt[:,ix[p]]); tt=ph[:,to].sum(1); of=fr if fr is not None else [z for z in range(11) if z not in to]; oo=ph[:,of].sum(1); allr=ph.sum(1)
    vf=nv[:,to].sum(1)
    for lab,a,b in per:
        i=np.where((IDX>=a)&(IDX<=b))[0]
        def reg(Y,Xs,se=True,clip=None):
            # day-to-day changes at the same hour, weekday effects removed by hour
            dY=Y[i]-Y[i-1]; X=[x[i]-x[i-1] for x in Xs]
            if clip: dY=np.clip(dY,-clip,clip)
            ok=np.isfinite(dY).all(1)&np.all([np.isfinite(x).all(1) for x in X],0); d=dow[i][ok]; f=lambda A_:A_-pd.DataFrame(A_).groupby(d).transform('mean').to_numpy()
            dY=f(dY[ok]); X=np.stack([f(x[ok]) for x in X],2); A_=np.einsum('dhi,dhj->ij',X,X); be=np.linalg.solve(A_,np.einsum('dhi,dh->i',X,dY)); e=dY-X@be; s=np.einsum('dhi,dh->di',X,e); I=np.linalg.inv(A_); vcv=I@(s.T@s)@I; return be,vcv
        be,vc=reg(y,[tt,oo]); bc,vcc=reg(y,[tt,oo],clip=50); c1=np.array([1,-1.]); bv,vv=reg(g,[vf]); 
        mm=model(fr,to,'middle',a,b); ml=model(fr,to,'low',a,b).mean(); mh=model(fr,to,'high',a,b).mean()
        R.append(dict(interface=n,period=lab,load_slope=be@c1*50,load_se=np.sqrt(c1@vc@c1)*50,load_slope_clipped=bc@c1*50,virtual_slope=-bv[0]*50,virtual_se=np.sqrt(vv[0,0])*50,sd_virtual_change=np.nanstd(vf[i]-vf[i-1]),model_low=ml,model_middle=mm.mean(),model_high=mh,model_median=np.median(mm.mean(0)),model_p90=np.quantile(mm,.9),model_clipped=np.minimum(mm,10).mean()))
R=pd.DataFrame(R).round(3); print(R.to_string()); R.to_csv(OUT+'impact_crosscheck.csv',index=False)
