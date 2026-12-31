from lib0 import *
import zipfile,os
B='https://www.eia.gov/electricity/wholesale/xls/archive/'
for y in range(2014,2025):
    f=f"ice_electric-{y}final.xls"+('x' if y>=2017 else '')
    print(f, desk.get(B+f,'raw/ice/'+f))
p=desk.get(B+'ice_electric-historical.zip','raw/icezip/h.zip')
z=zipfile.ZipFile(p)
for n in z.namelist(): print(n)
os.makedirs('raw/icehist',exist_ok=True)
for n in z.namelist():
    if n.lower().endswith(('.xls','.xlsx')): open('raw/icehist/'+os.path.basename(n),'wb').write(z.read(n))
