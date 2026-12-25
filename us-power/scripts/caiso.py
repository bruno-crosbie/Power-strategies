import sys;sys.argv=['x'];exec(open('/tmp/us/scripts/third_score.py').read().split("if __name__")[0])
D=D[D.m=='CAISO'].reset_index(drop=True);C=pd.Series(.5,index=D.index);S0,E0=pd.Timestamp('2022-01-01'),pd.Timestamp('2025-06-23')
def R(c=.5,**k):return rule(k=k.pop('k',.5),cost=C*0+c if 0 else C,**k)
p=R();O={}
for n,a,z in(('2022','2022-01-01','2022-12-31'),('2023','2023-01-01','2023-12-31'),('2024','2024-01-01','2024-12-31'),('2025H1','2025-01-01','2025-06-23'),('2025 unseen','2025-06-24','2025-12-31'),('2026','2026-01-01','2026-12-19'),('2026 Jan-Apr','2026-01-01','2026-04-30'),('2026 May on','2026-05-01','2026-12-19')):
    O[n]=sc(p,.75,pd.Timestamp(a),pd.Timestamp(z),['CAISO'])[0]
for u in D.hub.unique():O[u+' unseen']=sc(p.where(D.hub==u,0),.75,A,Z,['CAISO'])[0]
for n,h in(('h0-5',range(0,6)),('h6-9',range(6,10)),('h10-15',range(10,16)),('h16-21',range(16,22)),('h22-23',(22,23))):O[n+' unseen']=sc(p.where(D.h.isin(h),0),.75,A,Z,['CAISO'])[0]
for k in(0,.5,1,2,3):O[f'margin {k} unseen']=sc(R(k=k),.75,A,Z,['CAISO'])[0]
for f in(5,15,30):O[f'floor {f} unseen']=sc(R(fl=f),.75,A,Z,['CAISO'])[0]
O['equal size']=sc((D.e>1).astype(float).where(~D.stress,0),.75,A,Z,['CAISO'])[0]
O['all hours sell']=sc((1/D.sg.clip(lower=15)).fillna(0),.75,A,Z,['CAISO'])[0]
for h in(1,2,5):  # our offers push the day-ahead price down
    O[f'price impact ${h/10}/MWh']=sc(p,.75+h/10,A,Z,['CAISO'])[0]
pd.set_option('display.width',250);print(pd.DataFrame(O).T.round(2)[['net','t','sharpe','ex5','win','active','worst','gross']].to_string())
# money: scale so the largest offer is 50 MW a hub
s=p*15*50;d=(s*(D.s-.75))[D.date>=A].groupby(D.date).sum();v=s[D.date>=A];eq=d.cumsum();print('unseen 50MW max/hub: total',round(d.sum()),'per yr',round(d.sum()/len(d)*365),'MWh/day',round(v.sum()/544),'sd day',round(d.std()),'worst day',round(d.min()),'maxDD',round((eq-eq.cummax()).min()),'losing months',(d.groupby(d.index.to_period('M')).sum()<0).sum(),'of',d.index.to_period('M').nunique())
r=np.random.default_rng(1);q=sc(p,.75,A,Z,['CAISO'])[1].values;n=len(q);bs=[q[(np.concatenate([np.arange(i,i+10) for i in r.integers(0,n,55)])[:n])%n].mean() for _ in range(5000)];print('block bootstrap P(mean<=0)',np.mean(np.array(bs)<=0))
