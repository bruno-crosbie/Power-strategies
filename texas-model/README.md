# Texas power market model

A supply stack of the Texas (ERCOT) market built from the offer curve of every power station and battery, and a model of shortage risk in 2027.
Page: https://bruno-crosbie.github.io/Power-strategies/texas/

## Result, 1 July 2025 to 26 December 2026

| Mark (fixed in `RULES.md` before the test) | Result |
|---|---|
| Explains prices | Met. Rank correlation 0.92, error USD 5.52/MWh in hours under USD 200, 59% below a plain gas plant cost |
| Forecasts the day-ahead auction | Met, narrowly. Error USD 9.69/MWh, last price 13.25, linear regression 10.26 (t 0.4 between the two) |
| Adds to boosted trees | Not met. 9.59 to 9.58, t 0.1 |
| Ranks tight hours (above USD 100) | Not met. Score 0.76 alone against 0.91 for a logistic model. Adding the stack to that model does help, t 2.3 |
| Trades | Not met. USD 24,698 on 1 MW at USD 1/MWh cost, t 1.6 |

- Since 5 December 2025, batteries have made up 69% of the offers close to the clearing price when it was above USD 100.
- The 2027 fleet has 4.1 alert hours a year on average over the weather of 2001 to 2024, and 21% of years have at least one. 5 GW more constant demand raises this to 77%.
- 2025 and 2026 prices had been used by other studies in this repository, so they are new to this model only.
- The test was scored twice. From February 2026 ERCOT lists every 5-minute run, and 353 quarter-hours had been counted twice. No mark changed.
  Both sets of results are in `results/`. The first mark was computed once, because clearing is not affected by a double count.
- `explain.py` was run on the test before the fix. The shortage model, `page_data.py` and the price-setting shares were written after the test and have no pass mark.
- The shortage model was revised several times before the figures above. Early versions gave up to 67 alert hours a year. They left out some plant statuses,
  understated battery energy and counted the hot summer of 2026 as demand growth. `replay.py` checks the final dispatch against 2024 to 2026: no emergency, as in reality.

## Files

| File | Content |
|---|---|
| `RULES.md` | periods, pass marks and settings |
| `sced.py` | downloads the 60-day disclosure (report 13052) and reduces it to offers by fuel and unit records |
| `base.py` | hourly demand, output, prices and reserves |
| `gfs.py`, `reanalysis.py` | weather forecasts (NOAA GFS) and past weather (NASA POWER) |
| `quant.py` | day-ahead forecasts of demand, wind and solar |
| `stack.py`, `forecast.py` | the supply stack and its day-ahead run |
| `tune.py`, `score.py`, `post.py` | settings, test, follow-up tables |
| `explain.py` | clears the offers of the same hour, and the fuel at the margin |
| `avail.py`, `zones.py`, `adequacy.py`, `scenarios.py`, `replay.py` | shortage model, what-if cases and check |
| `page_data.py` | data for the page |

## Running it

`data/` is not stored (about 1 GB). `sced.py`, `gfs.py` and `reanalysis.py` download their own inputs. The workbooks in `data/raw/` were downloaded by hand from:

- ERCOT market reports 13060 and 13061 (hub prices), 13231 (system lambda and reserves), 25570 and 13091 (reserve prices), 13424 (wind and solar, saved as `WS_YYYY.xlsx`)
- ERCOT generation by fuel, native load by year, load by weather zone and weather year, and the monthly resource adequacy outlook (MORA)
- EIA-930 balance files and the EIA Henry Hub daily price

```
pip install -r requirements.txt
python sced.py && python base.py && python reanalysis.py && python quant.py && python stack.py
python forecast.py 2024-04-01 2026-12-27 data/run.parquet
python score.py data/run.parquet 2025-07-01 2026-12-26 && python post.py
python explain.py 2024-01-24 2025-07-01 && python explain.py 2025-07-01 2026-11-02
python avail.py && python zones.py && python scenarios.py && python page_data.py
```

`gfs.py first_day last_day file` is run once for each quarter before `quant.py`.
