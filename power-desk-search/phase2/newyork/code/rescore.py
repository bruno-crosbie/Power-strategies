from common2 import *
FIX='/home/user/desk/phase2/newyork/final_fix'
d0,da,lf=E.data(); d1,da1,lf1=E.data(d=FIX)
w0=pd.read_parquet('/home/user/desk/phase2/newyork/w_base.parquet'); W=E.run({'base':{}},'2004-01-01','2026-12-23',d1,da1,lf1); w1=W['base']; w1.to_parquet('/home/user/desk/phase2/newyork/w_fix.parquet')
A={'as scored':(w0,d0),'frozen orders, July 2026 prices filled':(w0,d1),'orders recomputed with filled prices':(w1,d1)}
R=[]
for k,(w,d) in A.items():
    p=E.pnl(w,d); 
    for a,b in(('2025-01-01','2026-12-23'),('2025-01-01','2025-12-31'),('2026-01-01','2026-12-23'),('2025-12-24','2026-12-23')): r=E.stat(p,a,b); R.append(dict(case=k,period=a+'..'+b,**r))
    n=(p.gross-p.cost); print(k,n['2026-07'].sum().round(),n['2026-07-01':'2026-07-20'].round().astype(int).to_dict().values()); q=n['2025':].resample('QS').sum().round(-3); print(q.to_dict().values())
    full=E.desk.score(p['2025':]); print({a:full[a] for a in('t','net_double_cost','net_ex_best','half1','half2','passes')})
R=pd.DataFrame(R); print(R.to_string()); R.to_csv(OUT+'july_2026_correction.csv',index=False)
