"""Every setting for the imbalance strategy in one place."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"            # downloaded raw data (not committed)
RESULTS = ROOT / "results"      # backtest outputs (committed)
for p in (DATA / "parts", RESULTS):
    p.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- history window and split
START = pd.Timestamp("2024-01-01", tz="UTC")
END = max(pd.Timestamp("2026-12-01", tz="UTC"), pd.Timestamp.now(tz="UTC").ceil("D") + pd.Timedelta(days=1))  # data runs up to tomorrow
TRAIN_END = pd.Timestamp("2025-07-01", tz="UTC")    # train: Jan 2024 - Jun 2025
VALID_END = pd.Timestamp("2026-01-01", tz="UTC")    # validation: Jul - Dec 2025 (ranking and tuning)
TEST_END = pd.Timestamp("2026-12-01", tz="UTC")     # test: Jan - Nov 2026 (locked, run once)

# ---------------------------------------------------------------- trade model
DECISION_LEAD = pd.Timedelta(minutes=90)   # decide 90 min before the period starts
PUBLISH_LAG = pd.Timedelta(minutes=30)     # a period's prices/outturn are public 30 min after it ends
MAX_MW = 50.0                              # position limit
COST_PER_MWH = 1.0                         # trading cost on every MWh traded
SLIPPAGE_STRESS = 3.0                      # extra £/MWh used in the slippage stress test
SPREAD_CLIP = 300.0                        # clip |SIP - MID| when training, so rare spikes don't dominate
