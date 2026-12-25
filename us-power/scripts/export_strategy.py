"""Page data for the California strategy: daily profit, market comparison and a replay of recent days."""
import sys,json;OUT=sys.argv[1];sys.argv=['x'];exec(open('/tmp/us/scripts/third_score.py').read().split("if __name__")[0])
X=pd.read_parquet('/tmp/us/third_spp.parquet');X['w']=.5;D=pd.concat([D,X],ignore_index=True);C=D.m.map({'PJM':1.,'ISONE':1.,'CAISO':.75}).fillna(.5);T=D.m.map({'PJM':1.,'ISONE':1.}).fillna(.5)
S0,E0=pd.Timestamp('2022-01-01'),pd.Timestamp('2025-06-23');p=rule(k=.5,cost=T);mk=[]
for m in('CAISO','SPP','NYISO','ISONE','ERCOT','MISO'):
    a=sc(p,C,S0,E0,[m])[0];b=sc(p,C,A,pd.Timestamp('2026-11-30') if m=='SPP' else Z,[m])[0];mk.append(dict(m=m,seen=round(a['net'],2),ts=round(a['t'],1),new=round(b['net'],2),tn=round(b['t'],1)))
K=D.m=='CAISO';Q=D[K].copy();Q['mw']=p[K]*15*50;Q['pl']=Q.mw*(Q.s-.75);d=Q.groupby('date').agg(pl=('pl','sum'),v=('mw','sum'));d=d[d.index>=S0]
u=d[d.index>=A];eq=u.pl.cumsum();yr=[dict(y=n,net=round(sc(p,C,pd.Timestamp(a),pd.Timestamp(z),['CAISO'])[0]['net'],2),pl=round(float(d.loc[a:z].pl.sum()))) for n,a,z in(('2022','2022-01-01','2022-12-31'),('2023','2023-01-01','2023-12-31'),('2024','2024-01-01','2024-12-31'),('2025 to June','2025-01-01','2025-06-23'),('2025 from June','2025-06-24','2025-12-31'),('2026','2026-01-01','2026-12-19'))]
rs=sc(p,C,A,Z,['CAISO'])[0];ss=sc(p,C,S0,E0,['CAISO'])[0];every=sc((1/D.sg.clip(lower=15)).fillna(0),C,A,Z,['CAISO'])[0]
rp=[];z=Q[(Q.hub=='SP-15 LMP')&(Q.date>='2026-10-15')]
for t,g in z.groupby('date'):
    g=g.sort_values('h')
    if len(g)==24:rp.append(dict(d=str(t.date()),da=g.da.round(1).tolist(),rt=(g.da-g.s).round(1).tolist(),mw=g.mw.round(0).astype(int).tolist(),st=bool(g.stress.iloc[0])))
J=dict(cut=str(A.date()),end=str(Z.date()),start=[str(i.date()) for i in d.index],pl=[round(float(v)) for v in d.pl],markets=mk,years=yr,unseen=rs,seen=ss,every=every,money=dict(total=float(u.pl.sum()),year=float(u.pl.sum()/len(u)*365),mwh=float(u.v.mean()),worst=float(u.pl.min()),dd=float((eq-eq.cummax()).min()),losing=int((u.pl.groupby(u.index.to_period('M')).sum()<0).sum()),months=int(u.index.to_period('M').nunique())),replay=rp)
json.dump(J,open(OUT,'w'),separators=(',',':'));print(json.dumps({k:J[k] for k in('markets','years','unseen','seen','every','money')},indent=0));print(len(rp),sum(any(r['mw']) for r in rp))
