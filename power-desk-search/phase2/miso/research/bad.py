import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from tr import *
P=panel(); z=np.load(O+'w/frz.npz'); W=np.zeros((len(z['i']),N,4),'float32'); W[:,ni.get_indexer(z['nodes'].astype(str))]=z['W']; i=idxs(range(2018,2025))
mr=pd.read_parquet(O+'mu_rt_new.parquet'); md=pd.read_parquet(O+'mu_da_new.parquet'); K=pd.read_parquet(O+'keys_new.parquet'); K.columns=['key']+list(K.columns[1:])
for d in('2022-12-23','2024-12-12','2021-02-16','2020-08-27','2023-10-02','2023-04-08'):
    t=at(d)-i[0]; g=(W[t]*P.fill[i[t]]*S.HRS*np.nan_to_num(P.sp[i[t]])); n=g.sum(1); o=np.argsort(n)[:4]; print(d,'gross by block',g.sum(0).round(-2).tolist(),'worst nodes',[(nodes[k],int(n[k]),types[k]) for k in o],'share of loss in worst 10',round(np.sort(n)[:10].sum()/n[n<0].sum(),2))
    f=lambda m:m[(m.t//24)==at(d)].groupby('k').mu.sum(); a,b=f(md),f(mr); x=(a.reindex(a.index.union(b.index)).fillna(0)-b.reindex(a.index.union(b.index)).fillna(0)); x=x.reindex(x.abs().sort_values(ascending=False).index)[:3]; print('   gap in shadow price, day sum',[(K.name[k],K['cont'][k][:30],int(v)) for k,v in x.items()])
