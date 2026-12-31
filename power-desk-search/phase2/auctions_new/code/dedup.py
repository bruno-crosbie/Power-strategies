"""second-round award files that repeat first-round awards: drop rows priced at round 1, not round 2"""
import pandas as pd, numpy as np
B='/home/user/desk/phase2/auctions_new/spp/'
A=pd.read_parquet(B+'awards.parquet').reset_index(drop=True); P=pd.read_parquet(B+'prices.parquet')
p=P.assign(n=P.n.astype(str),c=P.cls.astype(str),a=P.auc.astype(str)).set_index(['a','rnd','n','c','StartDate','EndDate']).px
print('price duplicates',p.index.duplicated().sum()); p=p[~p.index.duplicated()]
def d(rnd):
    k=lambda c: p.reindex(pd.MultiIndex.from_arrays([A.auc.astype(str),rnd,A[c].astype(str),A.cls.astype(str),A.StartDate,A.EndDate])).values
    return np.abs(k('src')-k('snk')-A.px.values)
own=d(A.rnd.values); r1=d(np.ones(len(A),int))
bad=(A.rnd==2)&~(own<.05)&(r1<.05); print('repeated',bad.sum(),A[bad].auc.astype(str).value_counts().head().to_dict(),'unmatched left',(~(own<.05)&~bad).sum(),A[~(own<.05)&~bad].auc.astype(str).value_counts().head().to_dict())
key=['auc','kind','mp','src','snk','bs','cls','StartDate','EndDate','mw','px','rnd']; print('identical rows same round',A.duplicated(key).mean().round(4))
A[~bad].to_parquet(B+'awards.parquet')
