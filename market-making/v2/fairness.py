"""Does the better forecast win from either side? Every rule set is played on 2022-23 with the two reference forecasts as given and
swapped between market maker and trader. `tilt` is the mean lead of the market maker over both ways: 0 means neither side starts ahead.

    python v2/fairness.py            -> v2/fairness.json, for rules.json as it stands (needs v2/data/contracts.parquet and Node)
"""
from __future__ import annotations

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from book import book
from engine2 import RULES
from reference import ReferenceMaker, ReferenceTrader

ROOT = Path(__file__).resolve().parent
JS = """const E=require(process.argv[1]);let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const {B,jobs,seeds}=JSON.parse(s);for(const k in B)if(Array.isArray(B[k]))B[k]=B[k].map(x=>x===null?NaN:x);
const W={...B,maker:B.trader,trader:B.maker,sdm:B.sdt,sdt:B.sdm};console.log(JSON.stringify(jobs.map(j=>[B,W].map(X=>seeds.map(z=>{const S=new E.Sim(X,j.R,new E.Maker(j.M),new E.Trader(j.T),z);while(S.step());
return [S.total.maker,S.total.trader,S.total.customers,S.trades,S.low]})))))})"""


def swap(jobs: list[dict], first="2022-01-01", last="2024-01-01", seeds=16) -> np.ndarray:
    """Array job x (as given, swapped) x seed x (maker, trader, customers, trades, lowest pot)."""
    c = pd.read_parquet(ROOT / "data/contracts.parquet"); B = book(c, first, last, list(RULES["products"])); B = {k: ([None if isinstance(x, float) and x != x else x for x in v.tolist()] if isinstance(v, np.ndarray) else v) for k, v in B.items()}
    jobs = [dict(R=RULES, M=ReferenceMaker.PARAMS, T=ReferenceTrader.PARAMS) | j for j in jobs]; n = os.cpu_count(); parts = [list(range(seeds))[i::n] for i in range(n)]
    run = lambda z: np.array(json.loads(subprocess.run(["node", "-e", JS, str(ROOT.parents[1] / "docs/terminal/js/engine.js")], input=json.dumps(dict(B=B, jobs=jobs, seeds=z)), text=True, capture_output=True, check=True).stdout))
    with ThreadPoolExecutor(n) as ex: return np.concatenate(list(ex.map(run, [p for p in parts if p])), axis=2)


def tilt(o: np.ndarray) -> np.ndarray: return (o[..., 0] - o[..., 1]).mean(axis=(-1, -2))


def main():
    o = swap([{}])[0]; m = o.mean(1).round(); lead = o[..., 0] - o[..., 1]
    r = dict(as_given=dict(maker=m[0, 0], trader=m[0, 1]), swapped=dict(maker=m[1, 0], trader=m[1, 1]), tilt=round(tilt(o)), better_forecast_ahead=[float((lead[0] > 0).mean()), float((lead[1] < 0).mean())], lowest_pot=o[..., 4].min().round(), seeds=o.shape[1])
    (ROOT / "fairness.json").write_text(json.dumps(r, indent=1)); print(json.dumps(r, indent=1))


if __name__ == "__main__": main()
