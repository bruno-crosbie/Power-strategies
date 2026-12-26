import sys, pandas as pd
sys.path.insert(0,'/home/user/power-strategies/power-desk-search/gb'); import strategy as S
S.SOURCES={k:S.SOURCES[k] for k in sys.argv[1].split(",")}
S.fetch(sys.argv[2],sys.argv[3],"/home/user/desk/phase2/gb/old")
print("done",sys.argv)
