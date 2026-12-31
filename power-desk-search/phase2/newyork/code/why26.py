from common2 import *
C=comp(); W=wbase(); n=len(IDX); yr=IDX.year.to_numpy()
G=np.nan_to_num(C['dap']-C['rtp']).astype(float)
# virtual volumes by zone from the zonal bid load file
z=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+'zbl/20*.parquet'))]); z['d']=z.ts.dt.normalize(); z['h']=z.ts.dt.hour
cols=pd.MultiIndex.from_product([Z,range(24)]); piv=lambda c:z.pivot_table(index='d',columns=['Name','h'],values=c,aggfunc='mean').reindex(index=IDX,columns=cols)
vl=piv('Virtual Load').to_numpy('float32'); vs=-piv('Virtual Supply').to_numpy('float32'); np.savez('/home/user/desk/phase2/newyork/virt.npz',vl=vl,vs=vs)
phys=sum(piv(c).to_numpy('float32') for c in('Energy Bid Load','Bilateral Load','Price Cap Load')); np.save('/home/user/desk/phase2/newyork/phys.npy',phys)
R=[]
for y in range(2004,2027):
    m=yr==y; g=G[m].reshape(-1,11,24); gd=g-g.mean(1,keepdims=True); w=W[m].reshape(-1,11,24)
    pr=(w*g).sum(); 
    R.append(dict(year=y,gross_k=pr/1e3,mw_h=np.abs(w).sum()/m.sum()/24,cross_zone_gap_sd=gd.std(),gap_mean_abs=np.abs(gd).mean(),capture=pr/(np.abs(w)*np.abs(gd)).sum(),hit=(np.sign(w)*gd>0)[w!=0].mean(),
      virt_load_mw=np.nanmean(vl[m].reshape(-1,11,24).sum(1)),virt_supply_mw=np.nanmean(vs[m].reshape(-1,11,24).sum(1)),vl_up=np.nanmean(vl[m].reshape(-1,11,24)[:,:5].sum(1)),vs_up=np.nanmean(vs[m].reshape(-1,11,24)[:,:5].sum(1)),vl_dn=np.nanmean(vl[m].reshape(-1,11,24)[:,5:].sum(1)),vs_dn=np.nanmean(vs[m].reshape(-1,11,24)[:,5:].sum(1))))
R=pd.DataFrame(R).round(3); print(R.to_string()); R.to_csv(OUT+'year_drivers.csv',index=False)
# how much of each year's gap is a repeating (usable) bias: squared mean by zone x hour x quarter against noise
