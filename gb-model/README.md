# GB power market model

A supply stack of the GB power market built from public data. Gas stations are ordered by running cost, and wind, nuclear, biomass, ten cables
and storage are added. The price is the point where supply meets demand. Page: https://bruno-crosbie.github.io/Power-strategies/market-model/

## Result, 1 January 2025 to 24 December 2026

| Mark (fixed in `RULES.md` before the test) | Result |
|---|---|
| Explains prices | Met. R squared 0.82 half-hourly, error GBP 12.42/MWh, 47% below a plain gas plant cost |
| Forecasts at 09:00 the day before | Met. Error GBP 11.76/MWh, last known price 20.50, linear regression 14.07 |
| Adds to boosted trees | Met. 12.19 to 11.59, 4.9% lower, t 3.0 |
| Trades the gap to the auction | Met, narrowly. GBP 13,247 on 1 MW at GBP 1/MWh cost, t 2.2. At GBP 2/MWh t 1.0, at GBP 3/MWh a loss |
| Helps the imbalance model | Not met. The gain is one day |

- 2025 and 2026 prices had been used by other studies in this repository, so they are new to this model only.
- The test was scored twice. The first forecast run used the monthly carbon average of the month in progress, which was not yet known. The second uses the
  last complete month. The level correction weight, chosen on 2024 by the same rule, changed from 0.50 to 0.75. No mark changed.
- `checks.py` was written after the test. It compares price moves after a wind or demand surprise, and which plant fills a change, with reality.
- In 2022 and 2023 the stack output given to the trees was fitted on the same years. This favours neither side in the test period but
  can make the trees trust the stack too much.

## Files

| File | Content |
|---|---|
| `RULES.md` | periods, pass marks and settings |
| `fetch.py` | downloads, about 3 minutes, no keys needed |
| `build.py` | model inputs, running cost of each gas unit, forecast of prices abroad |
| `model.py` | the stack, its solution and the fit |
| `study.py` | quarterly refits, test, imbalance check |
| `checks.py` | follow-up checks |
| `export.py` | data for the page, including tomorrow |

```
pip install -r requirements.txt
python fetch.py
python study.py fit 2024 && python study.py fit 2025 2026
python study.py again
python study.py score 2024 && python study.py score 2025 2026
python checks.py && python export.py
```

`history_auction.parquet` and `history_2h.parquet` come from `weather-engine/results`, or are copied to `data/weather`. Prices abroad (ENTSO-E) are
downloaded for the fit and are not stored in this repository.
