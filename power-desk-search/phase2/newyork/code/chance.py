from common2 import *
C=comp(); W=wbase(); G=np.nan_to_num(C['dap']-C['rtp']).astype(float); n=pd.Series((W*G-fees(W)).sum(1),index=IDX); rng=np.random.default_rng(1)
def boot(x,days,B=20000,L=30):
    k=int(np.ceil(days/L)); s=rng.integers(0,len(x)-L,(B,k)); c=np.r_[0,np.cumsum(x)]; return (c[s+L]-c[s]).sum(1)*days/(k*L)
def season(x,B=20000,L=30):   # resample 30-day blocks from the same time of year (within 45 days), other years
    out=np.zeros(B); a=x.index; yrs=sorted(set(a.year)); 
    for b in range(12):
        c0=b*30+rng.integers(0,30,B)*0; y=rng.integers(0,len(yrs),B); sh=rng.integers(-30,31,B); st=np.array([a.get_loc(pd.Timestamp(f'{u}-01-01')) for u in yrs]); s=np.clip(st[y]+c0+sh,0,len(x)-31); c=np.r_[0,np.cumsum(x.to_numpy())]; out+=c[s+30]-c[s]
    return out
act=n['2026'].sum(); R=[]
for lab,a,b in(('2016-25','2016','2025'),('2021-25','2021','2025'),('2022-25','2022','2025'),('2023-25','2023','2025'),('2024-25','2024','2025')):
    x=n[a:b]; z=boot(x.to_numpy(),357); w=season(x); R.append(dict(base=lab,mean_year_k=x.mean()*365/1e3,sd_year_k=z.std()/1e3,p_2026_or_worse=(z<=act).mean(),p_seasonal=(w<=act).mean(),p_loss_year=(z<0).mean()))
R=pd.DataFrame(R).round(3); print('2026 net',round(act),'\n',R.to_string()); R.to_csv(OUT+'chance_2026.csv',index=False)
r=[]
for lab,a,b in(('2016-24','2016','2024'),('2022-24','2022','2024'),('2025-26','2025','2026'),('2022-26','2022','2026'),('2016-26','2016','2026'),('2026','2026','2026')):
    x=n[a:b].to_numpy()
    for L in(10,30,60): z=boot(x,365,L=L); m=boot(x,len(x),L=L)*365/len(x); r.append(dict(base=lab,block_days=L,mean_k=x.mean()*365/1e3,lo90_mean=np.quantile(m,.05)/1e3,hi90_mean=np.quantile(m,.95)/1e3,lo95_mean=np.quantile(m,.025)/1e3,hi95_mean=np.quantile(m,.975)/1e3,one_year_p5=np.quantile(z,.05)/1e3,one_year_p95=np.quantile(z,.95)/1e3))
r=pd.DataFrame(r).round(0); print(r.to_string()); r.to_csv(OUT+'bootstrap_annual.csv',index=False)
# single events in 2026
q=n['2026']; ex=q.drop(pd.date_range('2026-01-24','2026-01-31')); print('2026 without 24-31 Jan',ex.sum().round(),'that week',q['2026-01-24':'2026-01-31'].round().astype(int).tolist(),'without 1-20 July',q.drop(pd.date_range('2026-07-01','2026-07-20')).sum().round())
print('monthly', (n['2025':].resample('MS').sum()/1e3).round().astype(int).tolist())
d=pd.DataFrame(dict(date=IDX,net=n.round(2),gross=(W*G).sum(1).round(2),mwh=np.abs(W).sum(1))); d[d.date>='2004'].to_csv(OUT+'daily_net_corrected.csv',index=False)
# --- who is on the other side: all virtuals and physical load, same yardstick (gap against the 11-zone load-weighted mean gap)
V=np.load('/home/user/desk/phase2/newyork/virt.npz'); vl,vs=np.nan_to_num(V['vl']).reshape(-1,11,24).astype(float),np.nan_to_num(V['vs']).reshape(-1,11,24).astype(float); ph=np.nan_to_num(np.load('/home/user/desk/phase2/newyork/phys.npy')).reshape(-1,11,24).astype(float)
g=G.reshape(-1,11,24); w=W.reshape(-1,11,24); yr=IDX.year.to_numpy(); wt=ph/np.maximum(ph.sum(1,keepdims=True),1); ref=(g*wt).sum(1,keepdims=True); gd=g-ref; T=[]
for y in range(2015,2027):
    m=yr==y; ours=(w*gd)[m].sum()/1e6; nv=vs-vl; same=(np.sign(nv-nv.mean(1,keepdims=True))==np.sign(w))&(w!=0)
    T.append(dict(year=y,ours_m=ours,virtual_supply_spread_m=(vs*gd)[m].sum()/1e6,virtual_load_spread_m=-(vl*gd)[m].sum()/1e6,virtual_total_m=((vs-vl)*g)[m].sum()/1e6,virtual_gwh=(vs+vl)[m].sum()/1e3,load_pays_m=(ph*g)[m].sum()/1e6,same_side=same[m].sum()/(w[m]!=0).sum(),up_net_vs=nv[m][:,:5].sum(1).mean(),dn_net_vl=-nv[m][:,5:].sum(1).mean()))
T=pd.DataFrame(T).round(3); print(T.to_string()); T.to_csv(OUT+'other_side.csv',index=False)
