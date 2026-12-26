# wind miss: real-time minus day-ahead cleared wind by block. Node sensitivity from 90 days of final gaps; two uses: rebuild days D-6..D-2, and forecast day D.
import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from tr import *
def miss():
    x=pd.read_parquet(O+'wind_2017.parquet'); x=x[x.reg.str.contains('North|Total|MISO',regex=True)]; x=x[x.reg=='North'] if (x.reg=='North').any() else x
    p=x.pivot_table(index=['d','h'],columns='kind',values='mw'); w=(p.rt-p.da)/1000.; g=w.groupby([w.index.get_level_values(0),blk[w.index.get_level_values(1)]]).mean().unstack(); return g.reindex(dates).values.astype('float32')     # GW, (T,4)
def build(P,a,b,L=90):
    """sens (b-a,N,4) $/MWh per GW using gaps to D-7; now: rebuilt recent gap days; fut: forecast increment for D from the mean miss of the last three known days (to D-2)"""
    w=np.nan_to_num(miss(),nan=0.); g=P.h['sp']; g=np.nan_to_num(g-np.nanmean(g,1,keepdims=True)).clip(-100,100); B=np.zeros((b-a,N,4),'float32'); fut=B.copy()
    for t in range(a,b):
        e=t-6; y=g[e-L:e]; x=w[e-L:e]; xm=x.mean(0); x=x-xm; B[t-a]=np.einsum('tb,tnb->nb',x,y)/((x*x).sum(0)+L*.25); fut[t-a]=B[t-a]*(w[t-4:t-1].mean(0)-xm)
    return B,fut
