"""Profit against size after own price impact: caps of 5 to 50 MW, two ways of cutting size, three impact cases, fee cases."""
import warnings; warnings.filterwarnings('ignore')
from impact2 import *
days=pd.date_range('2004-01-01','2026-12-23'); fx=E.data(d=P2+'final_fix')[0]; cols=fx.columns
rd=lambda n:pd.DataFrame(np.fromfile(P2+f'w/{n}.bin','int8').reshape(len(days),264).astype(float),index=days,columns=cols)
u=pd.read_parquet(P2+'uplift.parquet'); u=u[u.cat.str.startswith('DAM NYISO Bid Production Cost Guarantee (Internal')]; u['amt']=pd.to_numeric(u.amt)
V=np.load(P2+'virt.npz'); vs=np.nansum(V['vs'],1); ph=np.nan_to_num(np.load(P2+'phys.npy')); pal=np.nan_to_num(np.load(P2+'pal.npy')); rp=np.clip(pal-ph,0,None).sum(1)*(pal.sum(1)>0); tot=pd.Series(np.maximum(vs+rp,1),index=IDX)
g=lambda q:(u[q].groupby('d').amt.sum().reindex(IDX)/tot); dn=u.zone.isin(['MILLWD;DUNWOD;N.Y.C.','LONGIL'])
GP={'first-phase fees ($0.30 supply, $0.17 load)':None,'published fee, no guarantee charge':0*tot,'published fee + guarantee, upstate units except North':g(~dn&(u.zone!='NORTH')),'published fee + guarantee, upstate units':g(~dn),'published fee + guarantee, every unit':g(u.amt.notna())}
rate=pd.Series({y:.0862 for y in range(2004,2023)}|{2023:.1066,2024:.1333,2025:.1666,2026:.1919}); rs=pd.Series(rate.reindex(IDX.year).to_numpy()+.02,index=IDX)
PER=(('2016-21','2016','2021'),('2022-24','2022','2024'),('2025','2025','2025'),('2026','2026','2026'),('2025-26','2025','2026'),('2022-26','2022','2026'))
if __name__=='__main__':
    B=pd.read_parquet(P2+'w_fix.parquet'); V_={}
    for c in(5,10,15,20,25,30,40,50):
        V_[('cap only',c)]=rd('base' if c==50 else f'cap_{c}_MW')['2016':]; V_[('whole book scaled',c)]=(B*c/50).round()['2016':]
    R=[]; F=[]
    for (how,c),W in V_.items():
        if how!='cap only' and c==50: continue
        for case in(None,*CASES):
            k=0 if case is None else solve(W,case)[1]; base=E.pnl(W,fx)
            if case: pd.DataFrame(dict(k=k)).to_parquet(P2+f'imp_{how[:3]}_{c}_{case}.parquet')
            for p,a,b in PER: R.append(dict(method=how,cap=c,impact_case=case or 'none',period=p,impact_per_mwh=0 if case is None else round(k[a:b].sum()/base.mwh[a:b].sum(),3),**E.stat(base.assign(cost=base.cost+k),a,b)))
            if case in(None,'middle'):
                S=W.clip(lower=0).sum(axis=1); L=(-W).clip(lower=0).sum(axis=1)
                for fn,q in GP.items():
                    fee=base.cost if q is None else (S+L)*rs+S*q.reindex(S.index).fillna(0)
                    for p,a,b in PER[1:]: F.append(dict(method=how,cap=c,impact_case=case or 'none',charges=fn,period=p,fee_per_mwh=round(fee[a:b].sum()/base.mwh[a:b].sum(),3),**E.stat(base.assign(cost=fee+k),a,b)))
        pd.DataFrame(R).to_csv(OUT+'size_after_impact.csv',index=False); pd.DataFrame(F).to_csv(OUT+'size_fees.csv',index=False); print(how,c,flush=True)
