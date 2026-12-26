import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from h import *
from mask import estimate,recent,lastnz
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/miso'); import strategy as S
def back(E,near=30):
    up=(E>0).sum(2).astype('int8'); dn=(E<0).sum(2).astype('int8'); s=np.where(up+dn==0,0,np.where(dn>=up,-1,1)).astype('int8'); v,a=lastnz(s); return np.where(a>near,2,np.where(v<0,1,0)).astype('int8')
def panel():
    E,V,hv=evidence(); D,hr=reports(); R_=D.mean(2)>=.5; EB=back(E)
    flag=np.where(hr[:,None],R_,EB>=1); flag[~hv&~hr]=False                                    # days without bids or reports carry no flag
    miss=~hv&~hr; truth=np.where(hr[:,None],R_,estimate(E)>=1); truth[miss]=False
    fill=np.where(hr[:,None,None],1-D,(~truth)[:,:,None]).astype('float32')
    P=S.Panel(dates,nodes,types,np.asarray(sp),np.asarray(np.load(R+'b_dac.npy',mmap_mode='r')),np.asarray(np.load(R+'b_dal.npy',mmap_mode='r')),flag,fill,ESP); P.miss=miss; P.V=V; P.E=E; P.D=D; P.hr=hr; P.hv=hv; return P
if __name__=='__main__':
    P=panel(); print('ok share by year',{y:round(float(P.ok[(dates.year==y)][np.isfinite(P.sp[dates.year==y][:,:,0])].mean()),3) for y in range(2018,2025)},'fill',{y:round(float(P.fill[(dates.year==y)][np.isfinite(P.sp[dates.year==y])].mean()),3) for y in range(2018,2025)})
    print('no evidence days',P.miss[at('2018-01-01'):].sum(), 'sorted',(nodes[1:]>nodes[:-1]).all())
    for d in('2018-05-05','2022-08-08','2024-03-03'):
        z=np.load(f'/home/user/desk/miso/data/days/{d.replace("-","")}.npz'); j=ni.get_indexer(z['nodes'].astype(str)); print(d,len(j),(j<0).sum(),'max diff sp',np.nanmax(np.abs(P.sp[at(d),j]-z['sp'])),'dac',np.nanmax(np.abs(P.dac[at(d),j]-z['dac'])))
