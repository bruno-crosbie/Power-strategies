"""One full run: download data, build features, backtest the baseline, rebuild the dashboard.

    python run.py                 # download everything (~1-2 min), then backtest
    python run.py --no-download   # reuse data/ from the last download
"""
import json
import sys
import warnings

warnings.filterwarnings("ignore", category=FutureWarning)

import backtest
import dashboard
import data
import features
import swarm
from config import RESULTS

if __name__ == "__main__":
    if "--no-download" not in sys.argv:
        print("Downloading", flush=True)
        data.download_all()
    print("Building features", flush=True)
    df = features.build()
    print("Backtesting baseline", flush=True)
    result = backtest.run(df)
    (RESULTS / "baseline.json").write_text(json.dumps(result, indent=1))
    print("Scoring swarm variants", flush=True)
    swarm.main(final=False)
    page = dashboard.write(result)
    s = result["summary"]
    for p in ("train", "validation", "all"):
        print(f"  {p:<11} P&L £{s[p]['pnl_gbp']:>10,.0f}  {s[p]['trades']:>5} hours  "
              f"{s[p]['gbp_per_mwh']:+.2f} £/MWh  hit {s[p]['hit_rate']:.0%}  Sharpe {s[p]['sharpe']:+.2f}")
    print(f"Wrote {RESULTS / 'baseline.json'} and {page}")
