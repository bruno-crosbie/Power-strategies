import base as b, pandas as pd, numpy as np, csv, os
S,desk=b.S,b.desk; OUT="/home/user/power-strategies/power-desk-search/phase2/gb/"
def hourly(H,o,cost=0.5,exit="sip"):
    G=H.reindex(o.index); x=G.sip if exit=="sip" else G.mid if exit=="mid" else (G.sip+G.mid)/2
    q=S._fills(H,o).where(x.notna(),0.0); c=cost if np.isscalar(cost) else cost.reindex(o.index).ffill()
    return pd.DataFrame({"dd":o.dd,"q":q,"gross":(q*(x-G.da)).fillna(0.0),"cost":(q.abs()*c),"mwh":q.abs()})
def daily(h,start,end): return h.groupby("dd")[["gross","cost","mwh"]].sum().reindex(pd.date_range(start,end),fill_value=0.0)
def log(name,period,r,note=""):
    p=OUT+"trials.csv"; new=not os.path.exists(p)
    with open(p,"a",newline="") as f:
        w=csv.writer(f); 
        if new: w.writerow(["name","period","mwh","net","net_per_mwh","t","sharpe","note"])
        w.writerow([name,period,round(r["mwh"]),round(r["net"]),round(r["net_per_mwh"],2),round(r["t"],2),round(r["sharpe"],2),note])
def show(name,h,start,end,note="",lg=True):
    r=desk.score(daily(h,start,end),start=start,end=end)
    if lg: log(name,f"{start} to {end}",r,note)
    print(f"{name:34}{start[:10]} {end[:10]} mwh {r['mwh']:7.0f} net {r['net']:8.0f} /MWh {r['net_per_mwh']:6.2f} t {r['t']:5.2f} S {r['sharpe']:5.2f} dbl {r['net_double_cost']:7.0f} exbest {r['net_ex_best']:7.0f} {r['by_year']}",flush=True); return r
