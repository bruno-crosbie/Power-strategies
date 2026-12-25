import pandas as pd,glob
C=['hub','td','d0','d1','hi','lo','avg','chg','vol','n','ncp']
o=[]
for f in glob.glob('raw/ice/*')+glob.glob('raw/icehist/*'):
    for s,d in pd.read_excel(f,sheet_name=None,header=None).items():
        if d.shape[1]<11 or len(d)<5: continue
        d=d.iloc[1:,:11]; d.columns=C; d['src']=f.split('/')[-1]; o.append(d)
d=pd.concat(o)
for c in ['td','d0','d1']: d[c]=pd.to_datetime(d[c],errors='coerce')
for c in ['hi','lo','avg','vol','n','ncp']: d[c]=pd.to_numeric(d[c],errors='coerce')
d=d.dropna(subset=['td','d0','avg'])
print(d.groupby(['hub']).agg(n=('td','size'),a=('td','min'),b=('td','max'),v=('vol','mean'),nt=('n','mean')).to_string())
M={'Mid Columbia Peak':'midc','Mid C Peak':'midc','NEPOOL':'mass','Nepool MH DA LMP Peak':'mass'}
def h(x):
    y=x.lower()
    for k,v in [('mid','midc'),('nepool','mass'),('mass','mass'),('pjm','pjmw'),('indiana','indy'),('ercot','ercn'),('palo','pv'),('np','np15'),('sp','sp15')]:
        if k in y: return v
    return x
d['h']=d.hub.map(h)
d=d[d.d1<'2025-01-01'].sort_values(['h','td','d0'])
print(d.duplicated(['h','td']).sum(), d.duplicated(['h','d0']).sum())
d['days']=(d.d1-d.d0).dt.days+1
d.drop(columns=['hub','chg']).reset_index(drop=True).to_parquet('ice.parquet')
t=d.assign(y=d.td.dt.year)
print(t.pivot_table(index='y',columns='h',values='td',aggfunc='size').to_string())
print(t.pivot_table(index='y',columns='h',values='vol',aggfunc='median').to_string())
print(t.pivot_table(index='h',columns='days',values='td',aggfunc='size').to_string())
