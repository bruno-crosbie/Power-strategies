from impact2 import *; from genmatch import genlmp; import pickle
from curves import node
def main():
    C=comp(); mec=(C['dap']-C['daloss']+C['dacong']).reshape(-1,11,24)[:,2].ravel().astype(float); nodes=sorted(set(node.values())); sf=pd.read_parquet(P2+'sf.parquet'); out=[]
    con=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(D+'dacon/20*.parquet'))]); con['i']=POS.reindex(con.ts).to_numpy(); con=con.dropna(subset=['i']); con['i']=con.i.astype(int); con['mu']=con.mu.astype(float); con=con.groupby(['i','fac'],as_index=False).mu.sum()
    for y in range(2007,2022):
        L=pd.concat([genlmp(m) for m in pd.date_range(f'{y}-01-01',f'{y}-12-01',freq='MS')]).reindex(columns=nodes); i=POS.reindex(L.index).to_numpy(); L=L[~np.isnan(i)]; i=i[~np.isnan(i)].astype(int)
        K=sf[sf.year==y].facility.tolist(); A_=con[con.fac.isin(K)].pivot_table(index='i',columns='fac',values='mu',aggfunc='sum').reindex(index=i,columns=K).fillna(0).to_numpy(); e=mec[i]; Y=L.to_numpy(float)-e[:,None]; ok=np.isfinite(e)
        Q=np.c_[e,A_][ok]; wt=(1/(1+np.abs(np.nan_to_num(Y)).max(1)/50))[ok][:,None]; S=np.full((len(K)+1,len(nodes)),np.nan); good=np.isfinite(Y).mean(0)>.97; T=np.nan_to_num(Y[ok][:,good]); M=(Q*wt).T@Q; j=np.arange(1,len(M)); M[j,j]+=1e-3*np.trace(M[1:,1:])/len(K); S[:,good]=np.linalg.solve(M,(Q*wt).T@T)
        r=T-Q@S[:,good]; print(y,good.sum(),np.median(1-r.var(0)/T.var(0)).round(3),flush=True); o=pd.DataFrame(S[1:],columns=nodes); o['year']=y; o['facility']=K; out.append(o)
    pd.concat(out).to_parquet(P2+'sf_node_old.parquet')
main()
