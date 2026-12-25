"""SPP confirmation test: same settings as third.py, SPP prices after 23 June 2025 are inputs only."""
s=open('/tmp/us/scripts/third.py').read()
a,b=s.split("def job(i):")
a=a.replace("T=pd.concat(o+[N[(N.date>'2025-06-23')&(N.date<='2026-12-19')]])","SPN=pd.read_parquet('/tmp/us/spp_new.parquet');T=pd.concat(o+[N[(N.date>'2025-06-23')&(N.date<='2026-12-19')],SPN[(SPN.date>'2025-06-23')&(SPN.date<='2026-12-19')]])")
exec(a);F=[pd.Timestamp(x) for x in('2025-06-24','2026-01-01','2026-07-01','2027-01-01')]
NS=~((D.m=='SPP')&(D.date>'2025-06-23'))
def job(i):
    te=(D.date>=F[i])&(D.date<F[i+1])&(D.m=='SPP');tr=(D.date<F[i]-pd.Timedelta(days=2))&(D.date>='2021-03-15')&NS;x=[fitpred(D,P0,DA,tr,te,.6,q) for q in(1,2)];return te[te].index,np.mean([v[0] for v in x],0),np.mean([v[1] for v in x],0)
c="D['e']=np.nan"+b.split("D['e']=np.nan",1)[1]
c=c.replace("Parallel(4,","Parallel(3,").replace("/tmp/us/third.parquet","/tmp/us/third_spp.parquet").replace("D[['m','hub'","D=D[(D.m=='SPP')&(D.date>'2025-06-23')];D[['m','hub'")
exec(c)
