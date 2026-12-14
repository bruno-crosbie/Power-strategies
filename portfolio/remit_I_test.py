"""Run REMIT variant I once on Jan 2025 - Nov 2026 (the period variant E used as its test), for the portfolio.
Needs the REMIT data folder: REMIT_DATA=path/to/remit/data python portfolio/remit_I_test.py"""
import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent / "remit"
OUT = Path(__file__).resolve().parent / "results" / "inputs" / "remit_I_test.csv"
sys.path.insert(0, str(ROOT/"variants"/"I")); sys.path.insert(0, str(ROOT/"harness")); os.chdir(ROOT/"variants"/"I")
import pandas as pd
from evaluate import score, D
from model import make_trades
ev = pd.read_parquet(D+"events.parquet"); ev = ev[ev.publishTime.notna() & (ev.publishTime >= "2025-01-01") & (ev.publishTime < "2026-12-01")]
t = make_trades(ev)
for s in (0,3):
    r, tr = score(t, "test", slippage=s, return_trades=True)
    print(s, r)
    if s == 0:
        tr.to_csv(OUT, index=False)
