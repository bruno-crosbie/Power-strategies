"""Hourly hub table and features known when bids are due (day-ahead prices to D-1, real-time to D-2)."""
import pandas as pd,numpy as np
def feats(T):
    o=[]
    for (m,u),g in T.groupby(['m','hub'],sort=False):
        ix=pd.date_range(g.date.min(),g.date.max());A=g.pivot_table(index='date',columns='h',values='da').reindex(index=ix,columns=range(24));B=g.pivot_table(index='date',columns='h',values='rt').reindex(index=ix,columns=range(24));S=A-B
        sm=lambda X:(X+X.shift(1,axis=1).fillna(X)+X.shift(-1,axis=1).fillna(X))/3
        lv=S.abs().mean(axis=1).shift(2).rolling(60,min_periods=30).mean();sc=(lv+1)
        R=lambda X,w,n,k:sm(X.shift(k).rolling(w,min_periods=n).mean())
        F=dict(da=A,rt=B,s=S,sc=pd.DataFrame({h:sc for h in range(24)}),a28=R(A,28,14,1),a7=R(A,7,4,1),a1=A.shift(1),a7d=A.shift(7),r7=R(B,7,4,2),r28=R(B,28,14,2),r2=sm(B.shift(2)),s7=R(S,7,4,2),s28=R(S,28,14,2),s90=R(S,90,45,2),s365=R(S,365,150,2),
          sday=pd.DataFrame({h:S.mean(axis=1).shift(2).rolling(28,min_periods=14).mean() for h in range(24)}),vh=sm(S.shift(2).pow(2).rolling(60,min_periods=30).mean())**.5)
        d=pd.DataFrame({k:v.stack(future_stack=True) for k,v in F.items()});d.index.names=['date','h'];d=d.reset_index();d['m']=m;d['hub']=u;o.append(d.dropna(subset=['s','sc','s28','a28']))
    D=pd.concat(o,ignore_index=True)
    for c in('a28','a7','a1','a7d','r7','r28','r2'):D['x_'+c]=(D.da-D[c])/D.sc
    for c in('s7','s28','s90','s365','sday','vh'):D['z_'+c]=D[c]/D.sc
    D['lev']=D.da/D.sc;D['rt_da']=D.sc/(D.a28.abs()+5);D['dow']=D.date.dt.dayofweek;D['mon']=D.date.dt.month;D['y']=D.s/D.sc
    return D
X=['x_a28','x_a7','x_a1','x_a7d','x_r7','x_r28','x_r2','z_s7','z_s28','z_s90','z_s365','z_sday','z_vh','lev','rt_da','h','dow','mon']
