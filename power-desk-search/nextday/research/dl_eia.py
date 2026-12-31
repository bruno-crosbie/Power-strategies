from lib0 import *
import os
from concurrent.futures import ThreadPoolExecutor
B='https://www.eia.gov/electricity/wholesalemarkets/csv/'
J=[]
for y in range(2020,2025):
    for i in ['pjm','miso','isone']:
        for m in ['da','rt']: J.append(f'{i}_lmp_{m}_hr_hubs_{y}')
    J.append(f'caiso_lmp_da_hr_zones_{y}'); J.append(f'ercot_lmp_da_hr_hubs_{y}')
    J.append(f'nyiso_lmp_da_hr_zones_{y}')
    for q in range(1,5): J.append(f'caiso_lmp_rt_5min_zones_{y}Q{q}')
def f(n):
    p=f'raw/eia/{n}.csv'
    try:
        r=desk.get(B+n+'.csv',p)
        if r and open(p,'rb').read(15).startswith(b'<!'): os.remove(p); return n,'html'
        return n,bool(r)
    except Exception as e: return n,str(e)[:80]
with ThreadPoolExecutor(4) as ex:
    for r in ex.map(f,J): print(r)
B='https://www.iso-ne.com/static-assets/documents/'
for y in list(range(2003,2014)):
    print(y,desk.get(B+f'markets/hstdata/znl_info/hourly/{y}_smd_hourly.xls',f'raw/isone/{y}.xls',tries=1))
for u in ['2024/03/2024_smd_hourly.xlsx','2024/02/smd_hourly.xlsx','2024/01/2024_smd_hourly.xlsx','2024/04/2024_smd_hourly.xlsx']: print(u,desk.get(B+u,'raw/isone/2024.xlsx',tries=1))
