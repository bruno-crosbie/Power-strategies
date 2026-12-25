from lib0 import *
import zipfile,io,collections,datetime as dt
for m in ['200701','201007','201407','201707','201909','202107','202307','202410']:
    b=desk.get(f'http://mis.nyiso.com/public/csv/damlbmp/{m}01damlbmp_zone_csv.zip')
    z=zipfile.ZipFile(io.BytesIO(b)); print(m,[f'{i.filename[6:8]}:{i.date_time[1]}/{i.date_time[2]} {i.date_time[3]:02d}:{i.date_time[4]:02d}' for i in z.infolist()][:14])
