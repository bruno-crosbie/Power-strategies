# baseline pieces by year: A (nine sparse books) and V (forecast book), with and without the mask
import sys,time; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from pan import *
tag=sys.argv[1]; ys=[int(y) for y in sys.argv[2].split(',')]; P=panel()
if tag=='nomask': P.ok=np.ones_like(P.ok)
for y in ys:
    a=P.at(f'{y}-01-01'); b=P.at(f'{y}-12-31')+1; t0=time.time(); f=O+f'w/{tag}_{{}}_{y}.npy'
    if not os.path.exists(f.format('A')):
        A=[S._ensemble(P,a,b,members=[m]) for m in S.MEMBERS]; np.save(f.format('A'),np.stack(A).astype('float16'))
    t1=time.time()
    if not os.path.exists(f.format('V')):
        o=S._forecast(P,a,b); np.save(f.format('o'),o); t2=time.time(); V=S._forecast_book(P,o,a,b); np.save(f.format('V'),V.astype('float16')); print(tag,y,'A',round(t1-t0),'fc',round(t2-t1),'opt',round(time.time()-t2),flush=True)
