"""Second test: does the predictable part of the load error pay in ERCOT and New England? dev = prices already seen."""
import sys,os
M2=['ERCOT','ISONE']
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'models.py')).read().split("D['f_err']=wf(")[0]
src=src.replace("M=list(HUB);","M=['ERCOT','ISONE'];")
exec(src)
PR={'ERCOT':pd.read_parquet(R+sys.argv[1]),'ISONE':pd.read_parquet(R+sys.argv[2])}
END=pd.Timestamp(sys.argv[3])
base2=base+['demand_l2r']
D['derr_m7']=D.groupby(['m','b']).err.transform(lambda s:s.shift(2).rolling(7,min_periods=4).mean());D['derr_m28']=D.groupby(['m','b']).err.transform(lambda s:s.shift(2).rolling(28,min_periods=15).mean())
g=lambda:gb(n_estimators=200,num_leaves=12,min_child_samples=60)
D['f_out']=wf('err',base+['derr_l2','derr_m7','derr_m28','demand_l2r'],g,clip=.01)          # no operator forecast for day D
D['f_in']=wf('err',base+['gap','derr_l2','demand_l2r'],g,clip=.01)                           # uses the operator forecast for day D
for c in('dart','da','rt'):D[c]=np.nan
o=[]
for m in M2:
    p=blocks(PR[m][PR[m].index.get_level_values(0)<=END]);p['m']=m;o.append(p.reset_index())
D=D.drop(columns=['da','rt','dart']).merge(pd.concat(o),on=['m','date','b'],how='left');D['sp']=D.rt-D.da
for c in('f_out','f_in'):D[c+'z']=D[c]/D.mxd;D[c+'d']=D[c+'z']-D.groupby(['m','b'])[c+'z'].transform(lambda s:s.rolling(90,min_periods=30).mean())
D['tight']=((D.f_load-D.f_wind-D.f_solar)/D.mxd)
def ols(f):  # expanding, quarterly refit: spread on predicted error and predicted error x tightness
    out=pd.Series(np.nan,index=D.index)
    for t0 in pd.date_range('2022-07-01',END,freq='QS'):
        for m in M2:
            tr=(D.m==m)&(D.date<t0-pd.Timedelta(days=2))&D.sp.notna()&D[f].notna();te=(D.m==m)&(D.date>=t0)&(D.date<t0+pd.offsets.QuarterBegin(1,startingMonth=1))&D[f].notna()
            if tr.sum()<300:continue
            y=D.sp[tr];y=y.clip(*y.quantile([.01,.99]));X=lambda k:np.column_stack([D[f][k],D[f][k]*D.tight[k].fillna(.5)]);out[te]=make_pipeline(StandardScaler(),Ridge(50)).fit(X(tr),y).predict(X(te))
    return out
S={}
for f in('f_outz','f_inz'):
    q=ols(f)
    for h in(1,2,3):S[f'{f[:-1]} regression ${h}']=np.where(q.abs()>h,np.sign(q),0)
for f in('f_outd','f_ind'):
    sd=D.groupby(['m','b'])[f].transform(lambda s:s.rolling(180,min_periods=60).std())
    for k in(.5,1,1.5):S[f'{f[:-1]} sign {k} sd']=np.where(D[f].abs()>k*sd,np.sign(D[f]),0)
def score(s,a,z,cost=1.,det=False):
    x=D.assign(s=s);x=x[(x.date>=a)&(x.date<=z)&x.sp.notna()&x.f_out.notna()];L=LEN[x.b];x=x.assign(p=(x.s*x.sp-cost*x.s.abs())*L,v=x.s.abs()*L)
    d=x.groupby('date').p.sum();v=x.v.sum();b=x.groupby('m').p.sum()/x.groupby('m').v.sum();r=dict(net=d.sum()/v,t=nw(d)[1],ex5=(d.sum()-d.nlargest(5).sum())/v,mwh=int(v),**b.to_dict());r['t_'+M2[0]],r['t_'+M2[1]]=[nw(x[x.m==m].groupby('date').p.sum())[1] for m in M2]
    r['total']=d.sum();return (r,x) if det else r
if __name__=='__main__':
    for n,a,z in(('2022-07..2023',"2022-07-01","2023-12-31"),('2024..Jun25',"2024-01-01","2025-06-23"),('all seen',"2022-07-01","2025-06-23")):
        print(n);print(pd.DataFrame({k:score(s,a,z) for k,s in S.items()}).T.round(2).to_string())
