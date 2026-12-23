"""Rule-setting test on 2022-23 only: does the side of the table or the better forecast decide the winner?

Each maximum gap is played twice with the two reference forecasts swapped between maker and trader. `tilt` is half the sum
of the two maker-minus-trader results: zero means neither side of the table has a built-in advantage.
Run: python fairness.py  -> results/fairness.json   (needs run.py reference; uses the browser engine through Node; tests check it matches engine.py)
"""
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from engine import RULES
from maker.quoting import ReferenceMaker
from run import ROOT, sessions
from trader.reference import ReferenceTrader

JS = """const fs=require('fs'),MM=require(process.argv[1]),b=fs.readFileSync(process.argv[2]),J=JSON.parse(process.argv[3]);
const A=new Float64Array(b.buffer.slice(b.byteOffset,b.byteOffset+b.length));let p=0;const tk=k=>A.subarray(p,p+=k),n=J.n;
const start=tk(J.nd+1),sip=tk(n),unc=tk(n),ref=tk(12*n),a=tk(12*n),g=tk(12*n);const D=(m,t)=>({slot0:J.slot0,start,sip,unc,ref,maker:m,trader:t});
const out=J.jobs.map(j=>{const s=[0,0,0,0,0,0];for(let k=1;k<=J.seeds;k++){[[a,g],[g,a]].forEach(([m,t],w)=>{const r=MM.run(D(m,t),j.R,j.M,j.T,k);s[w*2]+=MM.sum(r.maker)/J.seeds;s[w*2+1]+=MM.sum(r.trader)/J.seeds;s[4+w]+=(r.nCustomer)*5/J.seeds/(n)})}return s});console.log(JSON.stringify(out))"""


def swap_test(v, jobs, seeds=8):
    """Plays each job (rules R, maker M, trader T) on 2022-23 with the two forecasts as given and swapped."""
    v = v[v.start < pd.Timestamp("2024-01-01", tz="UTC")]
    S = list(sessions(v)); start = np.cumsum([0] + [len(s[2]) for s in S]); cat = lambda i: np.concatenate([s[i].ravel() for s in S])
    f = ROOT / "data/fair.bin"; np.concatenate([start.astype(float), cat(2), cat(3), cat(6), cat(4), cat(5)]).tofile(f)
    arg = json.dumps(dict(n=int(start[-1]), nd=len(S), slot0=S[0][1], seeds=seeds, jobs=jobs))
    return json.loads(subprocess.run(["node", "-e", JS, str(ROOT.parent / "docs/market-making/js/mm-engine.js"), str(f), arg], text=True, capture_output=True, check=True).stdout)


def main():
    P, T = ReferenceMaker.PARAMS, ReferenceTrader.PARAMS; jobs, names = [], []
    def add(name, R={}, M={}): names.append(name); jobs.append(dict(R={**RULES, **R}, M={**P, **M}, T=T))
    for cap in (2, 4, 6, 8, 10): add(f"cap {cap}", {"cap": cap}, {"base": P["base"] * cap / 6, "width": P["width"] * cap / 6})
    still = dict(react=0, keep=0, spill=0, skew=0)
    add("active"); add("fixed quotes", M=still); add("position shift only", M={**still, "skew": P["skew"]}); add("trade reaction only", M={"skew": 0})
    o = swap_test(pd.read_parquet(ROOT / "data/views_reference.parquet"), jobs)
    rows = [dict(name=n, better_maker=dict(maker=round(a), trader=round(b)), better_trader=dict(maker=round(c), trader=round(d)),
                 tilt=round((a - b + c - d) / 2), customer_mw_per_slot=round(e, 2)) for n, (a, b, c, d, e, _) in zip(names, o)]
    (ROOT / "results").mkdir(exist_ok=True); (ROOT / "results/fairness.json").write_text(json.dumps(rows, indent=1))
    print(pd.json_normalize(rows).to_string())


if __name__ == "__main__":
    main()
