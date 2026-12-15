# Rolling ML study (lab tab "Rolling ML")

Walk-forward study of how the training window, decay, ridge penalty, retraining interval, gap, clipping and
trade thresholds change the result of one model: a ridge regression that predicts the GB imbalance spread
(SIP − MID) 90 minutes before each half-hour and trades up to 50 MW at MID. Jul 2021 – Dec 2026.

| File | Purpose |
|---|---|
| `build_dataset.py` | 13 inputs known at decision time from Elexon system prices, APX MID, WINDFOR and NDF vintages → `data/dataset.parquet` (not committed) |
| `engine.py` | Reference walk-forward engine on daily sufficient statistics (same algorithm as `docs/lab/js/rolling-engine.js`) |
| `zoo.py` | Six model families × six windows under the same rolling scheme → `results/zoo.json` |
| `live.py` | Daily paper trading of the adaptive layer (workflow `rolling.yml`, 20:30 UTC): settles finished days with the model frozen for them, then freezes the configuration and coefficients for the next day → `results/live_*`, `docs/lab/data/rolling_live.json` |
| `../lab/export_rolling.py` | Browser data `docs/lab/data/rolling.json` (int16 + scale, base64) |

Split: selection period Sep 2021 – Dec 2023; hold-out Jan 2024 – Dec 2026, locked in the page until revealed.

Rebuild: `python rolling/build_dataset.py <remit data dir>`, `python lab/export_rolling.py`, `cd rolling && python zoo.py`,
then copy `rolling/results/zoo.json` to `docs/lab/data/rolling_zoo.json`.
