from common2 import *
C=comp(); W=wbase(); G=np.nan_to_num(C['dap']-C['rtp']).astype(float); V=np.load('/home/user/desk/phase2/newyork/virt.npz'); sh=(-1,11,24)
vl,vs=np.nan_to_num(V['vl']).reshape(sh).astype(float),np.nan_to_num(V['vs']).reshape(sh).astype(float); g=G.reshape(sh); w=W.reshape(sh); yr=IDX.year.to_numpy()
ref=(np.abs(w)*0+g).mean(1,keepdims=True); gd=g-ref; nv=vs-vl; nd=nv-nv.mean(1,keepdims=True); s=np.sign(w)
rows=[]
for a,b in((2015,2021),(2022,2024),(2025,2025),(2026,2026)):
    m=((yr>=a)&(yr<=b))[:,None,None]&(w!=0); al=(nd*s)[m]; pr=(w*gd)[m]; mw=np.abs(w)[m]
    for lab,lo,hi in(('others >50 MW against us',-1e9,-50),('others within 50 MW',-50,50),('others 50-150 MW with us',50,150),('others >150 MW with us',150,1e9)):
        k=(al>lo)&(al<=hi); rows.append(dict(period=f'{a}-{b}',other_virtuals=lab,share_mwh=mw[k].sum()/mw.sum(),gross_per_mwh=pr[k].sum()/max(mw[k].sum(),1)))
T=pd.DataFrame(rows).round(3); print(T.pivot(index='other_virtuals',columns='period',values=['share_mwh','gross_per_mwh']).to_string()); T.to_csv(OUT+'crowding.csv',index=False)
# monthly: capture against how far other virtuals already lean our way
df=pd.DataFrame(dict(pr=(w*gd).sum((1,2)),pot=(np.abs(w)*np.abs(gd)).sum((1,2)),al=(nd*w).sum((1,2)),mw=np.abs(w).sum((1,2)),tot=(vs+vl).sum((1,2))/24),index=IDX)['2015':].resample('MS').sum(); df['cap']=df.pr/df.pot; df['lean']=df.al/df.mw
import scipy.stats as st; print('monthly capture vs lean: spearman',st.spearmanr(df.lean,df.cap),'\n vs total virtual MW',st.spearmanr(df.tot,df.cap)); print(df.groupby(df.index.year)[['cap','lean']].mean().round(3).T.to_string())
# is the gap itself smaller where the virtual total is larger? regress the east-west gap on net virtual flow
e=[5,6,7,8,9,10]; ew=g[:,e].mean(1)-g[:,:5].mean(1); fl=nv[:,:5].sum(1)-nv[:,5:].sum(1)
for a,b in((2015,2021),(2022,2024),(2025,2026)):
    m=(yr>=a)&(yr<=b); x=fl[m].ravel()/1000; y=np.clip(ew[m].ravel(),-100,100); print(a,b,'slope of east-minus-west gap on 1 GW of virtual west-to-east flow',round(np.polyfit(x,y,1)[0],2),'mean gap',y.mean().round(2))
# chain rule 2025 -> 2026 and 2022-24 -> 2026
def q(a,b): m=(yr>=a)&(yr<=b); return dict(mw=np.abs(w[m]).sum()/m.sum(),gap=(np.abs(w)*np.abs(gd))[m].sum()/np.abs(w[m]).sum(),cap=(w*gd)[m].sum()/(np.abs(w)*np.abs(gd))[m].sum())
B=q(2026,2026); R=[]
for lab,a,b in(('2025',2025,2025),('2022-24',2022,2024),('2016-24',2016,2024),('2023-24',2023,2024)):
    A=q(a,b); l={k:np.log(B[k]/A[k]) for k in A}; t=sum(l.values()); R.append(dict(base=lab,gross_ratio=np.exp(t),size_ratio=B['mw']/A['mw'],gap_ratio=B['gap']/A['gap'],capture_ratio=B['cap']/A['cap'],share_size=l['mw']/t,share_gap=l['gap']/t,share_capture=l['cap']/t))
R=pd.DataFrame(R).round(3); print(R.to_string()); R.to_csv(OUT+'why_2026.csv',index=False)
