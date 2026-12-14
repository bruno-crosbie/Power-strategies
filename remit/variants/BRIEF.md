# REMIT swarm brief (shared by all variants)
Goal: GB power. When a REMIT unplanned outage message is published, decide whether to BUY power (paper) for the next hours, and how much.

## Data (read-only, under /mnt/project-files/remit/data/ — a network mount: always use a trailing slash on the folder, never search the whole folder, do not write there)
- events.parquet: one row per unplanned outage event (first published revision). Cols: mrid, publishTime, eventStartTime, eventEndTime, assetId, affectedUnit, participantId, fuelType, eventType, normalCapacity, availableCapacity, lost_mw, cause, publish_lag_min, duration_h, year.
- hh_features.parquet: half-hourly grid (UTC column t) with mid (settled price, GBP/MWh), baseline (shared fair-price model), ssp (system price), niv, and day-ahead features known before 09:00 UTC on D-1: wind_fc, demand_fc, net_demand_fc, margin_fc (daily surplus MW), sp (0-47 local half-hour), dow, month, p_avg7, p_avg30, p_same_sp7.
  mid and ssp of the held half-hours are OUTCOMES: never use them as features for that trade.
- remit_all_revisions.parquet: every REMIT revision (no profile). If you use it (e.g. capacity already out), only use rows with publishTime < the event's publishTime.

## Harness (do not modify) — /home/user/remit/harness/
```python
import sys; sys.path.insert(0, "/home/user/remit/harness")
from evaluate import score, event_targets, PERIODS
tg = event_targets(horizon_h=6)   # index mrid: target_gbp_mwh = mean(mid - baseline) a long trade would earn, before costs
res = score(trades_df, "train")   # trades_df cols: mrid, size_mw (0..50), horizon_h (0.5..12)
res = score(trades_df, "val", slippage=3.0)
```
Costs GBP 2/MWh, max 50 MW open, daily loss limit GBP 10k are applied by the scorer.

## Rules
1. Train only on events with publishTime in 2021-01-01..2023-12-31. For tuning thresholds / hyperparameters, split inside that period (e.g. fit on 2021-22, tune on 2023). 
2. Score "val" (2024) ONCE at the end, with slippage 0 and 3. Never call score(..., "test") and never look at outcomes from 2025 onward.
3. Features for an event may only use: the event's own REMIT fields at publish time, day-ahead features (hh_features columns other than mid/ssp/niv/baseline-outcomes) for the half-hours being traded, and prices from before the event's delivery day minus 1.
4. Filter obviously bad timestamps (e.g. |publish_lag_min| > 1440) if you need to.
5. Keep code in your folder /home/user/remit/variants/<your_letter>/ : model.py that, when run, prints train and val results and writes trades_train.parquet, trades_val.parquet, and a function make_trades(events_df) usable later for the locked test and live runs.
6. Python 3, pandas, numpy, scikit-learn, lightgbm, shap are installed. Keep total runtime under ~15 minutes. Do not install other packages or make network calls.

## Report back (final message, under 250 words)
- one-paragraph plain-English description of the variant
- train and val results dicts (slippage 0 and 3)
- the parameters you chose and how you chose them
- the top drivers (what makes an outage worth trading)
- any leakage or data concerns
