import pandas as pd,glob
fr={}
for f in sorted(glob.glob('/tmp/w/ghcn/*.csv')):
    try: d=pd.read_csv(f,usecols=[0,1,2,3,5],names=['id','date','el','v','q'],header=0,dtype=str)
    except Exception as e: print(f,e); continue
    d=d[(d.date>='1975')&d.q.isna()]; k=f.split('/')[-1][:-4]; o={}
    for el in ['TMAX','TMIN','TAVG','PRCP','SNWD','AWND']:
        x=d[d.el==el]
        if len(x): o[el]=(x.date.min()[:4],x.date.max()[:6],int((x.date<'2015').sum()),int((x.date>='2015').sum()))
        s=pd.Series(pd.to_numeric(x.v).values,index=pd.to_datetime(x.date)); fr[(k,el)]=s[~s.index.duplicated()]
    print(k,o)
pd.DataFrame(fr).to_pickle('/tmp/w/wx.pkl')
