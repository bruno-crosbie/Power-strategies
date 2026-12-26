"""How fast traders' knowledge fades: margin per MWh of non-load holders' BUY awards, valued at the price of (a) the round they bought in, (b) round 2 of the same month for round 1 awards, (c) the last round one, two, three months later. Funding cut included, no costs."""
import sys; sys.path.insert(0,'/home/user/desk/phase2/auctions_new/src')
from ver import *
mk=T.Market('spp').load(); D=T.ne_data(mk); L=T.loads(mk); X=mk.X; X=X[(X.n==1)&(X.am==X.pm)].assign(cls=lambda d:d.cls.astype(str),k=lambda d:d.k.astype(str)); PR={r:X[X.rnd==r].groupby(['am','cls','k']).px.first().unstack('k') for r in (1,2)}; two=set(X[X.rnd==2].am)
A=mk.A[(mk.A.bs=='BUY')&(mk.A.n==1)&(mk.A.am==mk.A.pm)].assign(cls=lambda d:d.cls.astype(str),src=lambda d:d.src.astype(str),snk=lambda d:d.snk.astype(str),mp=lambda d:d.mp.astype(str)); R=[]
nx=lambda M,j:(M+j)
for M in pd.period_range('2015-06','2024-12',freq='M'):
    y=max(2014,M.year if M.month>=7 else M.year-1); a=A[(A.am==M)&~A.mp.isin(L[y])]
    for c in ('ON','OFF'):
        g=a[a.cls==c].groupby(['src','snk','rnd'],as_index=False).agg(mw=('mw','sum'),nh=('mp','nunique')); s,t=g.src.values,g.snk.values; h=mk.hrs[M][c]; p=np.nan_to_num(mk.pay(M,c,s,t)); w=g.mw.values
        for r in (1,2):
            k=(g.rnd==r).values
            if k.any(): R.append((str(M),c,f'own round {r}' if M in two else 'own single round',(w[k]*(p[k]-D.path(PR[r],(M,c),s[k],t[k]))).sum(),w[k].sum()*h,(1/h*w[k]*h+.1*w[k]*np.abs(D.path(PR[r],(M,c),s[k],t[k]))).sum()))
        if M in two:
            k=(g.rnd==1).values; q=D.path(PR[2],(M,c),s[k],t[k]); R.append((str(M),c,'round 1 awards at round 2 price',np.nansum(w[k]*(p[k]-q)),w[k].sum()*h,np.nansum(w[k]*(1+.1*np.abs(q)))))
        for j in (1,2,3):
            N=M+j
            if N>pd.Period('2024-12','M'): continue
            q=D.path(D.price,(N,N,c),s,t); z=np.nan_to_num(mk.pay(N,c,s,t)); hh=mk.hrs[N][c]; ok=np.isfinite(q); R.append((str(N),c,f'{j} month(s) later',(w[ok]*(z[ok]-q[ok])).sum(),w[ok].sum()*hh,(w[ok]*(1+.1*np.abs(q[ok]))).sum()))
o=pd.DataFrame(R,columns=['m','cls','when','gross','mwh','impact']); o['period']=np.where(o.m<'2021-10','2015-06 to 2021-09','2021-10 to 2024-12')
g=o.groupby(['period','when'])[['gross','mwh','impact']].sum(); g['gross_per_mwh']=g.gross/g.mwh; g['after_impact_admin']=(g.gross-g.impact)/g.mwh-.02
mm=o.groupby(['period','when','m'])[['gross','impact','mwh']].sum(); mm['net']=mm.gross-mm.impact-.02*mm.mwh; g['t_net']=mm.groupby(['period','when']).net.apply(lambda v:desk.nw_t(v,1)); g['t_gross']=mm.groupby(['period','when']).gross.apply(lambda v:desk.nw_t(v,1))
print(g.drop(columns=['gross','impact']).assign(mwh=g.mwh/1e6).round(3).to_string()); g.reset_index().round(4).to_csv('/home/user/power-strategies/power-desk-search/phase2/auctions_new/results/decay_of_trader_knowledge.csv',index=False)
