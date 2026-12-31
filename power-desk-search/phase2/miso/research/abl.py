# inputs removed in turn, settings moved, delays; search years 2018-2024, frozen module
import sys,time,gc; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/miso'); import strategy as S,numpy as np,pandas as pd,desk
O='/home/user/desk/phase2/miso/'; RES='/home/user/power-strategies/power-desk-search/phase2/miso/results/'; P=S.load(O+'dd','2024-12-31'); ys=list(range(2018,2025)); f0=S._cfeats; C={}
def cf(a,r,t):
    if t not in C: C[t]=f0(a,r,t)
    return C[t]
cols=None
S._cfeats=lambda a,r,t:(lambda u,x:(u,x if cols is None else x[:,cols]))(*cf(a,r,t)); D=[0,3,6,9,12,15,16,19,20]; Rr=[1,4,7,10,13,17,18,21,22]
fc={}; fc['full']=S.constraint_forecast(P,ys); cols=D+[24]; fc['no_rt']=S.constraint_forecast(P,ys); cols=Rr+[24]; fc['no_da']=S.constraint_forecast(P,ys); cols=None
fc['mean30']={t:(C[t][0],C[t][1][:,14].reshape(-1,4).T) for t in fc['full']}
for k in(1,3,7): fc[f'late{k}']={t:fc['full'][t-k] for t in fc['full'] if t-k in fc['full']}
C.clear(); gc.collect(); print('cf',flush=True)
def nf(names,**kw):   # several forecasts through one pass of the shift-factor model
    al={}
    for t in fc['full']:
        ks=np.unique(np.concatenate([fc[n][t][0] for n in names if t in fc[n]])); M=np.zeros((4*len(names),len(ks)),'float32')
        for i,n in enumerate(names):
            if t in fc[n]: u,p=fc[n][t]; M[4*i:4*i+4,np.searchsorted(ks,u)]=p
        al[t]=(ks,M)
    q=S.node_forecast(P,al,**kw); return {n:{t:x[:,4*i:4*i+4] for t,x in q.items()} for i,n in enumerate(names)}
ab=[(P.at(f'{y}-01-01'),P.at(f'{y}-12-31')+1) for y in ys]; idx=np.concatenate([np.arange(a,b) for a,b in ab]); Z=np.zeros(P.sp.shape[1:],'float32')
bk=lambda q:np.concatenate([S._norm(S._forecast_book(P,np.stack([q.get(t,Z) for t in range(a,b)]),a,b)).astype('float16') for a,b in ab])
ens=lambda **kw:np.concatenate([S._norm(S._ensemble(P,a,b,**kw)).astype('float16') for a,b in ab])
rows=[]
def sc(name,M,grp,**kw):
    d=S.settle(P,S._final(S._norm(M.astype('float32')),**kw),idx); n=d.gross-d.cost; r=dict(group=grp,version=name,gross_mw=round(d.mwh.mean()/24),net_k=round(n.sum()/1e3),net_per_mwh=round(n.sum()/d.mwh.sum(),3),t=round(desk.nw_t(n),2),t_2018_21=round(desk.nw_t(n[:'2021']),2),t_2022_24=round(desk.nw_t(n['2022':]),2),t_35c=round(desk.nw_t(d.gross-.35*d.mwh),2)); rows.append(r); print(r,flush=True); pd.DataFrame(rows).to_csv(RES+'ablation_and_settings.csv',index=False)
A=ens(); q=nf(list(fc)); np.save(O+'w/A_all.npy',A); V=bk(q['full']); np.save(O+'w/V_all.npy',V); Af=A.astype('float32'); 
Wf=S._final(S._norm(Af+.5*V)); np.savez_compressed(O+'w/frz.npz',W=Wf,i=idx,nodes=P.nodes,dates=P.dates.values)
sc('frozen version',Af+.5*V,'frozen'); sc('node-price books removed',V,'input removed'); sc('constraint forecast removed',Af,'input removed')
for n,l in(('no_rt','real-time constraints removed from the forecast'),('no_da','day-ahead constraints removed from the forecast'),('mean30','model replaced by the 30-day mean')): sc(l,Af+.5*bk(q[n]),'input removed')
for k in(1,3,7): sc(f'constraint files {k} days late',Af+.5*bk(q[f'late{k}']),'delay')
for m in(.25,1.,2.): sc(f'constraint weight {m}',Af+m*V,'setting')
for t in(2.,6.,10.): sc(f'smallest order {t} per 1,000 MW',Af+.5*V,'setting',thr=t)
for l in(8,10,14): sc(f'node prices {l} days old',ens(lag=l)+.5*V,'delay')
del q; gc.collect()
for lam,win in((3e4,60),(3e5,60),(1e5,30),(1e5,90)): sc(f'shift factors: shrinkage {lam:.0e}, {win} days',Af+.5*bk(nf(['full'],lam=lam,win=win)['full']),'setting')
P.ok=np.ones_like(P.ok); sc('dead-node mask removed',ens()+.5*V,'input removed')
