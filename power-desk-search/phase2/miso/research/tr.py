# printed columns: name, years, net k, net per MWh, t, t at 35c, gross MW, void share, worst day k, by year k
# trial harness: score a raw book (T',N,4) on live nodes, log it
import sys,time; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from pan import *
F='/home/user/power-strategies/power-desk-search/phase2/miso/'; LOGF=F+'trials.csv'; HR=S.HRS
def load(tag,k,ys): return np.concatenate([np.load(O+f'w/{tag}_{k}_{y}.npy') for y in ys],1 if k=='A' else 0)
def idxs(ys): return np.concatenate([np.arange(at(f'{y}-01-01'),at(f'{y}-12-31')+1) for y in ys])
def ev(P,W,ys,name,why='',stage='select',log=True,scale=S.SCALE,thr=S.THR,norm=True):
    i=idxs(ys); W=S._final(S._norm(W.astype('float32')) if norm else W.astype('float32'),scale,thr); d=S.settle(P,W,i); n=d.gross-d.cost; m=d.mwh.sum(); t=desk.nw_t(n); n35=d.gross-.35*d.mwh
    r=dict(name=name,stage=stage,years=f'{ys[0]}-{ys[-1]}',net_k=round(n.sum()/1e3),net_per_mwh=round(n.sum()/m,3),t=round(t,2),t_35c=round(desk.nw_t(n35),2),gross_mw=round(m/len(d)/24),void_share=round(d.void_mwh.sum()/(m+d.void_mwh.sum()),4),worst_day_k=round(n.min()/1e3,1),by_year_k=' '.join(str(round(v/1e3)) for v in n.groupby(n.index.year).sum()),why=why)
    print(' | '.join(str(v) for k,v in r.items() if k not in('why','stage')),flush=True)
    if log: pd.DataFrame([r]).to_csv(LOGF,mode='a',header=not os.path.exists(LOGF),index=False)
    return d,W
