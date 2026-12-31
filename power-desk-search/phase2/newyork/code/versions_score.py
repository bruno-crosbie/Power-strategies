import warnings; warnings.filterwarnings('ignore')
from impact2 import *
days=pd.date_range('2007-01-01','2026-12-23'); fx=E.data(d=P2+'final_fix')[0]; rd=lambda n:pd.DataFrame(np.fromfile(P2+f'v/{n}.bin','int8').reshape(len(days),264).astype(float),index=days,columns=fx.columns)
def table(names,case,per):
    R=[]
    for n in names:
        W=rd(n)[per[0][1]:per[-1][2]]; k=solve(W,case)[1] if case else 0; b=E.pnl(W,fx); x=b.assign(cost=b.cost+k)
        for p,a,z in per: r=E.stat(x,a,z); R.append(dict(version=n,impact_case=case or 'none',period=p,impact_per_mwh=round((k[a:z].sum() if case else 0)/b.mwh[a:z].sum(),3),**r)); 
    return pd.DataFrame(R)
if __name__=='__main__':
    names=sorted(f[:-4] for f in os.listdir(P2+'v') if f.endswith('.bin') and f[:2] in sys.argv[1:]); per=(('2007-21','2007-01-01','2021-12-31'),('2022-24','2022-01-01','2024-12-31'))
    T=table(names,'middle',per); print(T[['version','period','impact_per_mwh','net','per_mwh','t','mwh_day','sharpe','worst']].to_string()); p=OUT+'versions.csv'; T.to_csv(p,mode='a',header=not os.path.exists(p),index=False)
    for r in T.to_dict('records'): E.log('VER '+r['version'],r['period'],r,'after middle own impact')
