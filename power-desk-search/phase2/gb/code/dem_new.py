import dem_old as D, pandas as pd, json, urllib.parse, sys
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/common'); import desk
H={2022:'bb44a1b5-75b1-4db2-8491-257f23385006',2023:'bf5ab335-9b40-4ea4-b93a-ab4af7bce003',2024:'f6d02c0f-957b-48cb-82ee-09003f2ba759',2025:'b2bde559-3455-4021-b179-dfe60c0337b0'}
o=[pd.read_parquet("ext/histdem.parquet")]
for y,i in H.items(): o.append(pd.DataFrame(json.loads(desk.get("https://api.neso.energy/api/3/action/datastore_search_sql?sql="+urllib.parse.quote(f'SELECT "SETTLEMENT_DATE","SETTLEMENT_PERIOD","ND","TSD","EMBEDDED_WIND_GENERATION","EMBEDDED_SOLAR_GENERATION" FROM "{i}"'),region="gb"))["result"]["records"]))
pd.concat(o).to_parquet("ext/histdem.parquet")
nd=D.nd_half(); x,c=D.ndf_cardinal(nd); xh=x.resample("h").mean(); xh.rename("v").to_frame().to_parquet("ext/ndf_card.parquet"); e=xh-nd.resample("h").mean(); print(e.groupby(e.index.year).agg(["mean","std","count"]).round(0))
