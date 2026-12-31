from common2 import *
C=comp(); W=wbase().reshape(-1,11,24); G=np.nan_to_num(C['dap']-C['rtp']).astype(float).reshape(-1,11,24)
u=pd.read_parquet('/home/user/desk/phase2/newyork/uplift.parquet'); u=u[u.cat.str.startswith('DAM NYISO Bid Production Cost Guarantee (Internal')]; u['amt']=pd.to_numeric(u.amt)
a=u.groupby('d').amt.sum().reindex(IDX); up=u[~u.zone.isin(['MILLWD;DUNWOD;N.Y.C.','LONGIL'])].groupby('d').amt.sum().reindex(IDX)
V=np.load('/home/user/desk/phase2/newyork/virt.npz'); vs=np.nan_to_num(V['vs']).reshape(-1,11,24).astype(float); vl=np.nan_to_num(V['vl']).reshape(-1,11,24).astype(float); ph=np.nan_to_num(np.load('/home/user/desk/phase2/newyork/phys.npy')).reshape(-1,11,24).astype(float)
p='/home/user/desk/phase2/newyork/pal.npy'
if not os.path.exists(p):
    x=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+'pal/201[89]*.parquet')+glob.glob(D+'pal/202*.parquet'))]); x['d']=x.ts.dt.normalize(); x['h']=x.ts.dt.hour; c=[k for k in x if 'Load' in k][0]
    np.save(p,x.pivot_table(index='d',columns=['Name','h'],values=c,aggfunc='mean').reindex(index=IDX,columns=pd.MultiIndex.from_product([Z,range(24)])).to_numpy('float32'))
pal=np.nan_to_num(np.load(p)).reshape(-1,11,24).astype(float)
rp=np.clip(pal-ph,0,None).sum((1,2))*(pal.sum((1,2))>0); tot=vs.sum((1,2))+rp; ours=np.clip(W,0,None).sum((1,2)); R=[]
for y in range(2019,2027):
    m=(IDX.year==y)&a.notna().to_numpy()
    f=lambda pool:((pool.to_numpy()/np.maximum(tot,1))[m]*ours[m]).sum()/ours[m].sum()
    R.append(dict(year=y,dam_guarantee_m=a[m].sum()/1e6,upstate_part_m=up[m].sum()/1e6,virtual_supply_gwh_d=vs.sum((1,2))[m].mean()/1e3,physical_rt_purchases_gwh_d=rp[m].mean()/1e3,ceiling_per_mwh=f(a),upstate_only_per_mwh=f(up)))
R=pd.DataFrame(R).round(3); print(R.to_string()); R.to_csv(OUT+'guarantee_charge.csv',index=False)
n0=(W*G).sum((1,2)); S,L=np.clip(W,0,None).sum((1,2)),np.clip(-W,0,None).sum((1,2)); y=IDX.year.to_numpy(); sc={2025:.1666,2026:.1919}; rs=np.array([sc.get(k,.1333) for k in y]); T=[]
for lab,fs,ex in(('first-phase charges ($0.30, $0.17)',None,None),('published rate + $0.02 FERC, no guarantee charge',rs+.02,0),('same + guarantee, units outside NYC and Long Island',rs+.02,up),('same + guarantee, every internal unit (ceiling)',rs+.02,a)):
    if fs is None: c=S*.3+L*.17
    else: c=(S+L)*fs+S*(0 if isinstance(ex,int) else np.nan_to_num(ex.to_numpy())/np.maximum(tot,1))
    d=pd.DataFrame(dict(gross=n0,cost=c,mwh=S+L),index=IDX)
    for b in(('2025','2026'),('2025','2025'),('2026','2026')): r=E.stat(d,*b); T.append(dict(charges=lab,period='-'.join(sorted(set(b))),cost_per_mwh=round(float(d.loc[b[0]:b[1]].cost.sum()/d.loc[b[0]:b[1]].mwh.sum()),3),**r))
T=pd.DataFrame(T); print(T.to_string()); T.to_csv(OUT+'fees.csv',index=False)
