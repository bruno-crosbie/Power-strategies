"""SPP research panel: one row per path x class x month, inputs known before the last round, and the outcome. last month from argv."""
import sys; sys.path.insert(0,'/home/user/power-strategies/power-desk-search/phase2/auctions_new')
import transfer as T, numpy as np, pandas as pd
last=sys.argv[1]; first=sys.argv[2] if len(sys.argv)>2 else '2015-06'
mk=T.Market('spp').load(); D=T.ne_data(mk); L=T.loads(mk); A=mk.A
X=mk.X; X1=X[(X.n==1)&(X.am==X.pm)].assign(cls=lambda d:d.cls.astype(str),k=lambda d:d.k.astype(str))
P1=X1[X1.rnd==1].groupby(['am','cls','k']).px.first().unstack('k'); two=set(X1[X1.rnd==2].am.unique())
PL=D.long; phi=mk.fund.groupby(mk.fund.index.to_period('M')).mean()
def lk(t,key,a,b):
    if key not in t.index: return np.full(len(a),np.nan)
    r=t.loc[key]; v=np.append(r.values,np.nan); ix=r.index; return v[ix.get_indexer(b)]-v[ix.get_indexer(a)]
PLK={}
for z in PL.index: PLK.setdefault((z[0],z[3]),[]).append(z)
AN=A[(A.bs=='BUY')&(A.am.dt.month==6)]
R=[]; b=A[(A.bs=='BUY')&(A.am==A.pm)&(A.n==1)]
Q=pd.read_parquet('spp/pnl.parquet',columns=['am','pm','n','mp','bs','pnl','load','prod']); Q=Q[(Q['prod']=='prompt')&~Q.load]; Q=Q.assign(mp=Q.mp.astype(str)).pivot_table(index='pm',columns='mp',values='pnl',aggfunc='sum'); Q=Q[Q.index<=pd.Period(last,'M')-2]
def skilled(M):
    h=Q[Q.index<=M-2].iloc[-36:]; n=h.notna().sum(); t=h.mean()/h.std()*np.sqrt(n); return set(t[(n>=9)&(t>1.5)].index)
for M in pd.period_range(first,last,freq='M'):
    y=max(2014,min(2024,M.year if M.month>=7 else M.year-1)); a=b[(b.am==M-1)&~b.mp.astype(str).isin(L[y])]; a=a.assign(o=0)
    yy=pd.Period(f'{M.year-(M.month<6)}-06','M'); aa=AN[(AN.am==yy)&(AN.pm<=M)&~AN.mp.astype(str).isin(L[y])] if M>yy else AN[:0]; aa=aa[(aa.pm+(aa.n-1)>=M)].assign(o=1) if len(aa) else aa.assign(o=1); a=pd.concat([a,aa]); sk=skilled(M)
    if not len(a): continue
    g=a.assign(src=a.src.astype(str),snk=a.snk.astype(str),cls=a.cls.astype(str),mp=a.mp.astype(str)).groupby(['cls','src','snk']).agg(mwall=('mw','sum')).reset_index(); g['m']=M; raw=a.assign(src=a.src.astype(str),snk=a.snk.astype(str),cls=a.cls.astype(str),mp=a.mp.astype(str))[['cls','src','snk','mp','mw','o']]; raw['sk']=raw.mp.isin(sk)
    g['mw']=raw[raw.o==0].groupby(['cls','src','snk']).mw.sum().reindex(pd.MultiIndex.from_frame(g[['cls','src','snk']])).fillna(0).values
    g['nh']=raw[raw.o==0].groupby(['cls','src','snk']).mp.nunique().reindex(pd.MultiIndex.from_frame(g[['cls','src','snk']])).fillna(0).values
    for c in ('ON','OFF'):
        k=(g.cls==c).values; s,t=g.src[k].values,g.snk[k].values; H=mk.hrs[M][c]; q=lambda n,v: g.__setitem__(n,g[n] if n in g else np.nan) or g.loc.__setitem__((k,n),v)
        q('h',H); q('last',lk(D.price,(M-1,M-1,c),s,t)/mk.hrs[M-1][c]); q('r1',lk(P1,(M,c),s,t)/H if M in two else np.nan)
        y0=pd.Period(f'{M.year-(M.month<6)}-06','M'); an=[z for z in PLK.get((y0,c),[]) if z[1]<=M<=z[1]+z[2]-1]
        q('ann',lk(PL,an[0],s,t)/sum(mk.hrs[an[0][1]+j][c] for j in range(an[0][2]) if an[0][1]+j in mk.hrs) if an and an[0][1]+an[0][2]-1 in mk.hrs else np.nan)
        W=[]; f=[]
        for j in range(2,14):
            z=lk(D.month,(M-j,c),s,t); u=1-phi.get(M-j,.9); W.append(np.where(z>0,z*(1-u),z)/mk.hrs[M-j][c]); 
        W=np.array(W)
        with np.errstate(all='ignore'):
            import warnings; warnings.simplefilter('ignore')
            q('p12',np.nanmean(W,0)); q('s12',np.nanstd(W,0)); q('p3',np.nanmean(W[:3],0)); q('ly',W[10]); q('win',np.nanmean(W>0.02,0))
        w=mk.daily[c]; e=(M-1).to_timestamp()+pd.Timedelta(days=11); w=w[(w.index<=e)&(w.index>e-pd.Timedelta(days=30))]; ix=pd.Index(w.columns.astype(str)); V=np.append(np.nan_to_num(w.sum().values),np.nan); hh=16*21 if c=='ON' else 24*30-16*21
        q('r30',(V[ix.get_indexer(t)]-V[ix.get_indexer(s)])*.92/hh)
        q('px',lk(D.price,(M,M,c),s,t)/H); q('pay',mk.pay(M,c,s,t)/H)
    g['key']=g.cls+'_'+(g['last']*50).round().astype(str)+'_'+(g.r30*50).round().astype(str)+'_'+(g.p12*50).round().astype(str)
    raw=raw.merge(g[['cls','src','snk','key']],on=['cls','src','snk'])
    for nme,v in (('ne',raw[raw.o==0]),('nske',raw[(raw.o==0)&raw.sk]),('nae',raw[raw.o==1]),('nall',raw)): g[nme]=g.key.map(v.groupby('key').mp.nunique()).fillna(0)
    g['mwe']=g.key.map(raw[raw.o==0].groupby('key').mw.sum()).fillna(0); g=g.drop(columns=['key'])
    R.append(g)
o=pd.concat(R); o['m']=o.m.astype(str); f=o.select_dtypes('float').columns; o[f]=o[f].astype('float32'); o.to_parquet(f'spp/panel2_{last}.parquet'); print(o.shape); print(o.isna().mean().round(3).to_dict())
