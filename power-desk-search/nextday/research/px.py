import pandas as pd,glob,numpy as np
# ISO-NE workbooks: HE local; on-peak HE8-23
o=[]
for f in sorted(glob.glob('raw/isone/*.xls*')):
    x=pd.ExcelFile(f); s=[k for k in x.sheet_names if k.upper() in('ISONE CA','ISO NE CA','ISONECA','ISO NE','NEPOOL')]
    hub=[k for k in x.sheet_names if 'HUB' in k.upper()]
    n=(s+hub)[:1]
    print(f,x.sheet_names[:4],n)
    if not n: continue
    d=x.parse(n[0]); d.columns=[str(c).strip() for c in d.columns]
    c={k.upper().replace('_',''):k for k in d.columns}
    da=next((c[k] for k in ['DALMP'] if k in c),None); rt=next((c[k] for k in ['RTLMP'] if k in c),None)
    hr=next(k for k in d.columns if k.lower() in('hour','hr_end','hrend'))
    h=pd.to_numeric(d[hr].astype(str).str.extract(r'(\d+)')[0],errors='coerce')
    e=pd.DataFrame({'date':pd.to_datetime(d['Date'],errors='coerce'),'he':h,'da':pd.to_numeric(d[da],errors='coerce'),'rt':pd.to_numeric(d[rt],errors='coerce')})
    o.append(e)
d=pd.concat(o).dropna(subset=['date','he']); print(d.date.min(),d.date.max(),d.he.value_counts().sort_index().head(3))
d.to_parquet('px/isone_h.parquet')
