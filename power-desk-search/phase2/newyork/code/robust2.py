import sys,time; sys.path.insert(0,'/home/user/desk/phase2/newyork/src'); from common2 import *
FIX='/home/user/desk/phase2/newyork/final_fix'; dart,da,lf=E.data(d=FIX); X,F,nm=E.S.features(dart,da,lf); t=time.time()
per=[('2004-15','2004','2015'),('2016-21','2016','2021'),('2022-24','2022','2024'),('2025','2025','2025'),('2026','2026','2026'),('2025-26','2025','2026')]; R=[]
def run(V,F=F,**k):
    for n,w in E.run(V,'2004-01-01','2026-12-23',dart,da,lf,F,nm,X,fast=True,**k).items():
        p=E.pnl(w,dart)
        for a,b,c in per: r=E.stat(p,b,c); R.append(dict(variant=n,period=a,**r)); E.log('ROB '+n,a,r,'diagnostic, corrected July 2026')
    print(n,round(time.time()-t),flush=True); pd.DataFrame(R).to_csv(OUT+'robustness_2.csv',index=False)
F1=np.zeros_like(F); F1[1:]=F[:-1]; run({'every input one day older':{}},F=F1,delay=1)
F2=np.zeros_like(F); F2[2:]=F[:-2]; run({'every input two days older':{}},F=F2,delay=2); del F1,F2
run({'covariance half-life 90':{}},vh=90); run({'covariance half-life 360':{}},vh=360); run({'covariance off-diagonal 0.3':{}},shr=.3); run({'covariance off-diagonal 0.7':{}},shr=.7)
