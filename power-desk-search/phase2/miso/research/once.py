# one score of the frozen module. usage: once.py tag data_dir start end
import sys,json; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/miso'); import strategy as S,numpy as np,pandas as pd,desk
tag,dd,a,b=sys.argv[1:5]; O='/home/user/desk/phase2/miso/'; RES='/home/user/power-strategies/power-desk-search/phase2/miso/results/'; P=S.load(O+dd,b); K={}
def rec(f,k):
    def g(*x,**y): r=f(*x,**y); K.setdefault(k,[]).append(r); return r
    return g
S._ensemble=rec(S._ensemble,'A'); S._forecast_book=rec(S._forecast_book,'V'); W,i=S.books(P,a,b); np.savez_compressed(O+f'w/once_{tag}.npz',W=W,i=i,nodes=P.nodes,dates=P.dates.values); R=[]
for n,w in(('frozen version',W),('node-price books alone',S._final(S._norm(np.concatenate(K['A'])))),('constraint book alone',S._final(S._norm(np.concatenate(K['V']))))):
    d=S.settle(P,w,i); net=d.gross-d.cost; r=desk.score(d); s=dict(version=n,period=f'{d.index[0]:%Y-%m-%d} to {d.index[-1]:%Y-%m-%d}',days=len(d),gross_mw=d.mwh.mean()/24,net_k=net.sum()/1e3,net_per_mwh=net.sum()/d.mwh.sum(),t=r['t'],t_35c=desk.nw_t(d.gross-.35*d.mwh),net_35c_k=(d.gross-.35*d.mwh).sum()/1e3,net_double_cost_k=r['net_double_cost']/1e3,net_ex_best5_k=r['net_ex_best']/1e3,half1_k=r['half1']/1e3,half2_k=r['half2']/1e3,worst_day_k=r['worst']/1e3,void_share=d.void_mwh.sum()/(d.void_mwh+d.mwh).sum(),open_mw=d.open_mwh.mean()/24); R.append({k:round(float(v),3) if not isinstance(v,str) else v for k,v in s.items()}); print(json.dumps(R[-1]),flush=True)
    y=net.groupby(net.index.year); t=pd.DataFrame(dict(version=n,net=y.sum().round(),mwh=d.mwh.groupby(d.index.year).sum().round(),t=y.apply(desk.nw_t).round(2),net_35c=(d.gross-.35*d.mwh).groupby(d.index.year).sum().round())); t.index.name='year'; t['net_per_mwh']=(t.net/t.mwh).round(3); print(t.to_string(),flush=True); t.to_csv(RES+f'{tag}_by_year.csv',mode='w' if n[0]=='f' else 'a',header=n[0]=='f')
    if n[0]=='f': o=d.assign(net=net).round(2); o.index.name='date'; o.to_csv(RES+f'daily_{tag}.csv')
pd.DataFrame(R).to_csv(RES+f'{tag}_score.csv',index=False)
