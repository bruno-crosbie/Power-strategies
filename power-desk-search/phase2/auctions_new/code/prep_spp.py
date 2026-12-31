"""SPP auctions -> prices and awards. Products ending after 2025-01-01 are dropped (locked)."""
import pandas as pd,glob,re
B='/home/user/desk/phase2/auctions_new/spp'
P,A=[],[]
for f in sorted(glob.glob(B+'/auc/*.csv')):
    b=f.split('/')[-1]
    if 'BINDING' in b: continue
    y,kind,m=re.match(r'(\d{4})_(Annual|Monthly)_(?:TCR_)?Auction_(\d\d)',b).groups(); r=re.search(r'Round_(\d)',b,re.I); r=int(r.group(1)) if r else 1
    x=pd.read_csv(f); x.columns=[c.strip() for c in x.columns]
    x=x.rename(columns={'Market Participant Short Name':'mp','Market Participant Long Name':'mpl','ClearingPrice':'px','Clearing Price':'px','SourceSink':'n','Source':'src','Sink':'snk','Type':'bs','Class':'cls','MW':'mw','TCR ID':'id','MarketParticipant':'mp','Market Participant':'mp'})
    x['StartDate']=pd.to_datetime(x.StartDate); x['EndDate']=pd.to_datetime(x.EndDate)
    x['auc']=f'{y}-06' if kind=='Annual' else f'{y}-{m}'; x['rnd']=r; x['kind']=kind[0]
    x=x[x.EndDate<='2025-01-01']
    if 'CLEARING_PRICE' in b: P.append(x[['auc','kind','rnd','n','cls','StartDate','EndDate','px']])
    else:
        if 'mp' not in x: print('no names',b,list(x.columns)); x['mp']='?'
        if 'id' not in x: x['id']=0
        x['id']=pd.to_numeric(x.id,errors='coerce').fillna(0)
        if 'mpl' not in x: x['mpl']=x.mp
        A.append(x[['id','auc','kind','rnd','mp','mpl','src','snk','bs','cls','StartDate','EndDate','mw','px']])
P=pd.concat(P); A=pd.concat(A)
for d in (P,A):
    for c in d.select_dtypes(['object','str']): d[c]=d[c].astype(str).str.strip().astype('category')
print(P.cls.cat.categories,A.bs.cat.categories,A.cls.cat.categories,A.id.dtype)
P.to_parquet(B+'/prices.parquet'); A.to_parquet(B+'/awards.parquet'); print(P.shape,A.shape)
g=A.groupby(['auc','rnd'],observed=True).agg(n=('mw','size'),mw=('mw','sum'),mp=('mp','nunique'),s=('StartDate','nunique'),names=('mpl','nunique')); print(g.to_string())
