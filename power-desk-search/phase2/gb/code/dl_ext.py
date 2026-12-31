import sys, os, urllib.parse
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
from concurrent.futures import ThreadPoolExecutor
base="https://raw.githubusercontent.com/alexanderkell/elecsim/HEAD/elecsim/data/raw/electricity_price/csv_price/"
def f(n):
    p=f"/home/user/desk/phase2/gb/ext/elecsim/{n}.csv"
    r=desk.get(base+urllib.parse.quote(f"N2EX Day Ahead Auction Prices ({n}).csv"),p,region="gb")
    return n,bool(r),os.path.getsize(p) if r else 0
with ThreadPoolExecutor(4) as ex: print(list(ex.map(f,["2.1"]+list(range(1,60)))))
