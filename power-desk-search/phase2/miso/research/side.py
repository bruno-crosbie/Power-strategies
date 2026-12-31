# do other virtual traders lean the same way at our node-blocks? every 7th day; and correlation with the other desks
import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from imp import *
P=panel(); z=np.load(O+'w/frz.npz'); W=np.zeros((len(z['i']),N,4),'float32'); W[:,ni.get_indexer(z['nodes'].astype(str))]=z['W']; i=idxs(range(2018,2025)); R_=[]; last=None
for u in range(0,len(i),7):
    t=i[u]; d=int(dates[t].strftime('%Y%m%d')); s=str(d)[:6]
    if s!=last: a=pd.read_parquet(O+f'bids/{s}_agg.parquet'); a=a[a.c>=0]; z_=np.load(O+f'bids/{s}_cls.npz',allow_pickle=True); last=s; j=ni.get_indexer(z_['nodes'].astype(str))
    r=np.where(z_['days']==d)[0]
    if not len(r): continue
    c=np.full(N,-1); k=j>=0; c[j[k]]=z_['cls'][r[0]][k]; x=a[a.d==d]; net=np.zeros((c.max()+2,4)); np.add.at(net,(x.c.values,x.b.values),np.where(x.inc,1,-1)*x.clr.values); o=net[c]; o[c<0]=0; w=W[u]*P.fill[t]; m=np.abs(w)*S.HRS; g=w*S.HRS*np.nan_to_num(P.sp[t]); q=np.where(np.abs(o)<1,'others flat or absent',np.where(np.sign(o)==np.sign(w),'same side as others','against others'))
    R_.append(pd.DataFrame(dict(q=q[w!=0],m=m[w!=0],g=g[w!=0],y=d//10000)))
r=pd.concat(R_); t=r.groupby('q')[['m','g']].sum(); t['share_of_mwh']=t.m/t.m.sum(); t['gross_per_mwh']=t.g/t.m; t.round(3).to_csv(RES+'by_side_of_other_traders.csv') if 'RES' in globals() else t.round(3).to_csv(F+'results/by_side_of_other_traders.csv'); print(t.round(3).to_string())
n=pd.read_csv(F+'results/daily_search_2018_2024.csv',index_col=0,parse_dates=True).net; B='/home/user/power-strategies/power-desk-search/results/'; o=[]
for f,l in(('miso_ridge_ens_search','first-phase MISO A'),('miso_ridge_ml_search','first-phase MISO B'),('ny_congestion_neutral_search','New York spreads'),('ne_ftr_book_search','New England rights'),('crr_follow_search','California rights'),('auction_cashout_search','GB auction to cash-out')):
    x=pd.read_csv(B+f+'.csv',index_col=0); x.index=pd.to_datetime(x.index.astype(str)); v=x.net if 'net' in x else x.gross-x.cost; a,b=[k.groupby([k.index.year,k.index.month]).sum() for k in(n,v)]; j=pd.concat([a,b],axis=1,join='inner').dropna(); o.append(dict(strategy=l,months=len(j),monthly_correlation=round(j.corr().iloc[0,1],2)))
o=pd.DataFrame(o); o.to_csv(F+'results/correlation.csv',index=False); print(o.to_string())
