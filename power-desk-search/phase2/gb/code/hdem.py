import sys, json, urllib.parse, pandas as pd
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
A="https://api.neso.energy/api/3/action/"
def sql(q): return json.loads(desk.get(A+"datastore_search_sql?sql="+urllib.parse.quote(q),region="gb"))["result"]["records"]
D="9847e7bb-986e-49be-8138-717b25933fbb"
r=[]
for k in range(0,36000,9000): r+=sql(f'SELECT * FROM "{D}" WHERE "_id">{k} AND "_id"<={k+9000} ORDER BY "_id"')
pd.DataFrame(r).to_parquet("ext/cardinal.parquet"); print(len(r))
P="08e41551-80f8-4e28-a416-ea473a695db9"; r=[]
for k in range(0,101000,20000): r+=sql(f'SELECT "_id","Datetime","Demand_Forecast","Demand_Outturn","Publish_Datetime" FROM "{P}" WHERE "_id">{k} AND "_id"<={k+20000} ORDER BY "_id"')
pd.DataFrame(r).to_parquet("ext/hhperf.parquet"); print(len(r))
H={2015:'cc505e45-65ae-4819-9b90-1fbb06880293',2016:'3bb75a28-ab44-4a0b-9b1c-9be9715d3c44',2017:'2f0f75b8-39c5-46ff-a914-ae38088ed022',2018:'fcb12133-0db0-4f27-a4a5-1669fd9f6d33',2019:'dd9de980-d724-415a-b344-d8ae11321432',2020:'33ba6857-2a55-479f-9308-e5c4c53d4381',2021:'18c69c42-f20d-46f0-84e9-e279045befc6'}
o=[]
for y,i in H.items():
    q=sql(f'SELECT "SETTLEMENT_DATE","SETTLEMENT_PERIOD","ND","TSD","EMBEDDED_WIND_GENERATION","EMBEDDED_SOLAR_GENERATION" FROM "{i}"'); print(y,len(q),q[0]); o+=q
pd.DataFrame(o).to_parquet("ext/histdem.parquet")
