# depth tables for the frozen book, search years. Book weights from w/frz.npz; pieces recomputed only where needed.
import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from imp import *
RES=F+'results/'; ys=list(range(2018,2025)); P=panel(); z=np.load(O+'w/frz.npz'); W=np.zeros((len(z['i']),N,4),'float32'); W[:,ni.get_indexer(z['nodes'].astype(str))]=z['W']; i=idxs(ys)
def tab(x,m,by,name,c=.25):
    d=pd.DataFrame(dict(k=np.asarray(by),g=x,m=m)).groupby('k',sort=True).agg(gross=('g','sum'),mwh=('m','sum')); d['net']=d.gross-c*d.mwh; d['net_per_mwh']=d.net/d.mwh; d['share_of_mwh']=d.mwh/d.mwh.sum(); d=d.round(3); d.index.name=name; d.to_csv(RES+f'by_{name}.csv'); print(d.to_string())
d=S.settle(P,W,i); net=d.gross-d.cost; out=d.assign(net=net).round(2); out.index.name='date'; out.to_csv(RES+'daily_search_2018_2024.csv'); y=d.index.year
r=pd.DataFrame({'gross':d.gross.groupby(y).sum(),'mwh':d.mwh.groupby(y).sum(),'net':net.groupby(y).sum(),'net_35c':(d.gross-.35*d.mwh).groupby(y).sum(),'t':net.groupby(y).apply(desk.nw_t),'worst_day':net.groupby(y).min(),'void_mwh':d.void_mwh.groupby(y).sum(),'open_energy':d.energy.groupby(y).sum()}); r['net_per_mwh']=r.net/r.mwh; r.index.name='year'; r.round(3).to_csv(RES+'by_year.csv'); print(r.round(2).to_string())
q=W*P.fill[i]*S.HRS; g=q*np.nan_to_num(P.sp[i]); m=np.abs(q); dt=dates[i]
tab(g.sum((1,2)),m.sum((1,2)),dt.month,'month'); tab(g.sum((0,1)),m.sum((0,1)),['0 night HE1-6,24','1 morning HE7-11','2 midday HE12-17','3 evening HE18-23'],'block')
gn,mn=g.sum((0,2)),m.sum((0,2)); tab(gn,mn,types,'node_type'); area=np.array([x.split('.')[0].replace('_','') [:4] for x in nodes]); 
L=dict(West='OTP MDU MEC MECB GRE NSP MP SMP DPC MMPA WAUE MRES MPC ALTW MHEB MPW BEPC'.split(),Wisconsin='WEC WPS MGE ALTE UPPC WPPI WR'.split(),Central='AMIL AMMO CILC CIN IPL HE SIGE SIPC BREC LGEE CWLP CWLD IP AMRN DUK VECT IMPA HMPL CINE DEI AECI TVA EEI GLH IPLS OVEC'.split(),East='CONS DECO MECS NIPS MICH METC NIPSC AEP'.split(),South='EES LAGN CLEC LAFA LEPA SME ENTG CSWS EAI EMBA EGSL ELI ENO ETI SMEP AECC LOUI TEXA MISS ARKA'.split())
reg=np.array([next((k for k,v in L.items() if any(a==x[:len(a)] for a in v)),'Other') for x in area]); tab(gn,mn,reg,'region'); print('other',pd.Series(area[(reg=='Other')&(mn>0)]).value_counts().head(8).to_dict())
o=pd.DataFrame(dict(node=nodes,gross=gn,mwh=mn)); o['net']=o.gross-.25*o.mwh; o=o.sort_values('net',ascending=False); o[['net','gross','mwh']]=o[['net','gross','mwh']].round(0); pd.concat([o.head(15),o.tail(10)]).to_csv(RES+'best_worst_nodes.csv',index=False); top=ni.get_indexer(o.node[:10]); w2=W.copy(); w2[:,top]=0; dd=S.settle(P,w2,i); print('top 10 nodes share',round(o.net[:10].sum()/net.sum(),2),'t without',round(desk.nw_t(dd.gross-dd.cost),2),'nodes used',int((mn>0).sum()),'orders a day',round(float((W!=0).sum()/len(W))),'median MW',np.median(np.abs(W[W!=0])))
sd=np.where(W>0,g,0).sum((1,2)),np.where(W<0,g,0).sum((1,2)); print('supply gross',round(sd[0].sum()/1e3),'demand gross',round(sd[1].sum()/1e3))
k=net.sort_values(); pd.DataFrame(dict(net=k[:20].round(0))).to_csv(RES+'worst_days.csv'); print(k[:12].round(0).to_dict()); eq=net.cumsum(); print('drawdown',round((eq-eq.cummax()).min()/1e3),'without best 5',round((net.sum()-net.nlargest(5).sum())/1e3),'best 20 share',round(net.nlargest(20).sum()/net.sum(),2))
rr,im,sh=run(P,W,ys,10); rr.to_csv(O+'impact_rows.csv',index=False); print('impact',im,sh); by=rr.assign(y=rr.d//10000,x=rr.n5*S.HRS[rr.b.values],m=rr.gmw*S.HRS[rr.b.values]).groupby('y')[['x','m']].sum(); print((by.x/by.m).round(3).to_dict())
imp_y=(by.x/by.m); base=imp_y.reindex(y).values; T_=[]
for s in(.25,.5,1,2,3,5,8,12):
    for lab,c in(('25c',.25),('35c',.35)):
        n=s*(d.gross-(c+base*s)*d.mwh); T_.append(dict(gross_mw=round(s*d.mwh.mean()/24),size=s,cost=lab,net_per_year_k=round(n.sum()/len(n)*365/1e3),t=round(desk.nw_t(n),2),impact_per_mwh=round(float((base*s*d.mwh).sum()/d.mwh.sum()),3)))
t=pd.DataFrame(T_); t.to_csv(RES+'size_against_profit.csv',index=False); print(t.to_string())
