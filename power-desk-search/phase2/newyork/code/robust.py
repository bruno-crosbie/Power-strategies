import sys,time,pickle; sys.path.insert(0,'/home/user/desk/phase2/newyork/src'); from common2 import *
FIX='/home/user/desk/phase2/newyork/final_fix'; dart,da,lf=E.data(d=FIX); X,F,nm=E.S.features(dart,da,lf); t=time.time()
G={'last 10 days bias (m10)':['m10'],'40-day bias (m40)':['m40'],'600-day bias (m600)':['m600'],'neighbouring hours':['s40','s600'],'weekday or weekend bias':['dow'],'overnight real-time of D-1':['part','bpart'],'Central East spread':['b_ce'],'Long Island spread':['b_li'],'West spread':['b_we'],'all three spreads':['b_ce','b_li','b_we'],'load forecast level':['b_load','b_loadhi'],'price level':['b_px'],'zone load shares':['b_nyc','b_longil'],'load shape':['b_shape']}
V={'base':{},'slow averages only':dict(keep=E.SLOW),'conditional inputs only':dict(drop=E.SLOW)}
V|={'drop: '+k:dict(drop=v) for k,v in G.items()}
V|={f'hurdle {h}x cost':dict(hurdle=h) for h in(0,1,1.5,3,4)}
V|={f'target ${k}':dict(target=float(k)) for k in(5000,7500,10000,20000,30000)}
V|={f'cap {c} MW':dict(cap=float(c)) for c in(5,10,15,20,25,30,40,75,100)}
V|={f'fit half-life {b} days':dict(bd=b) for b in(500,1000,3000)}
V|={'without '+z:dict(dead=[z]) for z in Z}
per=[('2004-15','2004','2015'),('2016-21','2016','2021'),('2022-24','2022','2024'),('2025','2025','2025'),('2026','2026','2026'),('2025-26','2025','2026')]
R=[]; W={}
def run(V,**k):
    o=E.run(V,'2004-01-01','2026-12-23',dart,da,lf,k.pop('F',F),nm,X,fast=True,**k)
    for n,w in o.items():
        p=E.pnl(w,dart); 
        for a,b,c in per: r=E.stat(p,b,c); R.append(dict(variant=n,period=a,**r)); E.log('ROB '+n,a,r,'diagnostic, corrected July 2026')
        w.to_numpy('int8' if np.abs(w.to_numpy()).max()<127 else 'int16').tofile(f'/home/user/desk/phase2/newyork/w/{n.replace(" ","_").replace("/","_").replace("$","")}.bin') 
    print(list(o)[:2],len(o),round(time.time()-t),flush=True); pd.DataFrame(R).to_csv(OUT+'robustness.csv',index=False)
os.makedirs('/home/user/desk/phase2/newyork/w',exist_ok=True)
K=list(V); 
for j in range(0,len(K),12): run({k:V[k] for k in K[j:j+12]})
run({'covariance half-life 90':{}},vh=90); run({'covariance half-life 360':{}},vh=360); run({'covariance off-diagonal 0.3':{}},shr=.3); run({'covariance off-diagonal 0.7':{}},shr=.7)
F1=np.zeros_like(F); F1[1:]=F[:-1]; run({'every input one day older':{}},F=F1,delay=1)
F2=np.zeros_like(F); F2[2:]=F[:-2]; run({'every input two days older':{}},F=F2,delay=2)
