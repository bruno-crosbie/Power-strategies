import fit as F, pandas as pd, sys, os
H=pd.read_parquet(F.E.b.B+"H_search.parquet"); H=H[H.dd<="2025-12-31"]; c=F.S.features_a(H)[0].columns
G={"wind":[x for x in c if x.startswith("wind")]+["werr","res","res_x","res7","ramp","gap"],
"demand":[x for x in c if x.startswith("ndf")]+["res","res_x","res7","ramp","gap"],
"all_forecasts":[x for x in c if x.startswith(("wind","ndf","sol","ewind"))]+["werr","res","res_x","res7","ramp","gap"],
"solar_embedded":[x for x in c if x.startswith(("sol","ewind"))],"this_morning":["odm","ods","oniv"],"two_days_back":["dm2","dm14","ds14","d2dm","d2ds","d2niv"],
"past_auction_price":["p1","p7","loglev"],"calendar":["we","mon","sin","cos"]+[x for x in c if x[0]=="h" and x[1:].isdigit()],"generation_mix":["nimp2","gas2"],"own_price":["p","pk_p"],
"tight":["res_x","res7","ramp","gap","res"]}
J={**{f"abl_{k}":dict(drop=v) for k,v in G.items()},"train365":dict(train=365),"train730":dict(train=730),"refit3":dict(refit=3),"refit12":dict(refit=12)}
for n in sys.argv[1].split(","):
    if os.path.exists(F.E.b.B+f"fit/{n}.pkl"): continue
    print(n,flush=True); F.save(F.fit(H,"2023-01-01","2025-12-31",**J[n]),n)
print("all done")
