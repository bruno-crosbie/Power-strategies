"""Which holders serve load: share of a firm's annual-auction BUY MW that sits on allocated (ARR/LTCR) paths."""
import pandas as pd,glob,re
R='/home/user/desk/phase2/auctions_new/'
def spp():
    A=pd.read_parquet(R+'spp/awards.parquet'); A=A[(A.kind=='A')&(A.bs=='BUY')]; o=[]
    for y in range(2014,2025):
        L=[]; nm=set()
        for f in glob.glob(f'{R}spp/arr/{y}_*'):
            x=pd.read_csv(f); L.append(x[['Source','Sink','Class']].drop_duplicates())
            if 'Market Participant Short Name' in x: nm|=set(x['Market Participant Short Name'].astype(str))
        k=set(map(tuple,pd.concat(L).astype(str).drop_duplicates().values))
        a=A[A.auc==f'{y}-06']; hit=[t in k for t in zip(a.src.astype(str),a.snk.astype(str),a.cls.astype(str))]
        g=a.assign(h=a.mw*hit).groupby('mp',observed=True).agg(mw=('mw','sum'),h=('h','sum')); g['share']=g.h/g.mw; g['named']=g.index.astype(str).isin(nm); o.append(g.assign(y=y).reset_index())
    return pd.concat(o)
def miso():
    import zipfile,io
    A=pd.read_parquet(R+'miso/awards.parquet',filters=[('auc','in',['Annual23Auc','Annual24Auc'])]); A=A[A.Type=='BUY']; o=[]
    for y in (2023,2024):
        Z=zipfile.ZipFile(f'{R}miso/auc/{y}0401_ftr_allocation_summary.zip'); n=[k for k in Z.namelist() if 'by Path' in k][0]
        X=pd.read_excel(io.BytesIO(Z.read(n)),sheet_name=None); x=[v for v in X.values() if 'SOURCE_NAME' in v][0]
        x=x[x.MW>0]; k=set(zip(x.SOURCE_NAME.astype(str),x.SINK_NAME.astype(str)))
        a=A[A.auc==f'Annual{y-2000}Auc']; hit=[t in k for t in zip(a.Source.astype(str),a.Sink.astype(str))]
        g=a.assign(h=a.MW*hit).groupby('MarketParticipant',observed=True).agg(mw=('MW','sum'),h=('h','sum')); g['share']=g.h/g.mw; o.append(g.assign(y=y).reset_index().rename(columns={'MarketParticipant':'mp'}))
    return pd.concat(o)
if __name__=='__main__':
    s=spp(); s.to_csv(R+'spp/load.csv',index=False); m=miso(); m.to_csv(R+'miso/load.csv',index=False)
    for d in (s,m):
        d=d[d.mw>0]; print(d.assign(b=pd.cut(d.share,[-.01,.001,.1,.3,.5,.7,.9,1.01])).groupby(['y','b'],observed=True).agg(n=('mp','size'),mw=('mw','sum')).mw.unstack().round(0).to_string()); print(d.assign(b=pd.cut(d.share,[-.01,.001,.1,.3,.5,.7,.9,1.01])).groupby(['y','b'],observed=True).size().unstack().to_string())
    print(s[(s.y==2023)].sort_values('mw',ascending=False).head(40).to_string())
    print(m[(m.y==2023)].sort_values('mw',ascending=False).head(40).to_string())
