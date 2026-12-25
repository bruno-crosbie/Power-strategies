"""Score rules-second-test.md once. Usage: second_score.py ercot.parquet isone.parquet last_day"""
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'second.py')).read().split("if __name__=='__main__':")[0])
K='f_out regression $1';r,x=score(S[K],'2025-06-24',END,det=True);d=x.groupby('date').p.sum()
out=dict(rule=K,start='2025-06-24',end=str(END.date()),days=len(d),result=r,seen=score(S[K],'2022-07-01','2025-06-23'),others={k:score(s,'2025-06-24',END) for k,s in S.items() if k!=K})
sp=[]
for f in('f_out','f_in'):
    for m in M2:
        q=D[(D.m==m)&(D.date>='2025-06-24')&(D.date<=END)].dropna(subset=['sp','err',f]);sd=q.err.std();y=q.sp.clip(*q.sp.quantile([.01,.99]))
        w=sm.OLS(y,sm.add_constant(np.column_stack([q[f]/sd,(q.err-q[f])/sd]))).fit(cov_type='HAC',cov_kwds={'maxlags':20})
        sp.append(dict(m=m,signal=f,pred=float(w.params.iloc[1]),unpred=float(w.params.iloc[2]),t_pred=float(w.tvalues.iloc[1]),t_unpred=float(w.tvalues.iloc[2]),r2=float(1-((q.err-q[f])**2).sum()/((q.err-q.err.mean())**2).sum()),n=len(q)))
out['split']=sp
x['side']=x.s;out['always']={m:float(-D[(D.m==m)&(D.date>='2025-06-24')&(D.date<=END)].sp.mean()) for m in M2}
A=score(S[K],'2022-07-01',END,det=True)[1];e=A.groupby(['date','m']).p.sum().unstack().fillna(0);out['daily']=dict(start=[str(z.date()) for z in e.index],**{m:[round(float(v),1) for v in e[m]] for m in M2})
json.dump(out,open(R+'second.json','w'));print(json.dumps({k:v for k,v in out.items() if k not in('daily','others')},indent=1));print(pd.DataFrame(out['others']).T.round(2).to_string());print(d.nlargest(5),d.nsmallest(5));print('drift check seen',out['seen']['net'])
