# US power tests

Code behind the [US power and gas page](https://bruno-crosbie.github.io/Power-strategies/us/).

Selling California power day-ahead, chosen by a weather model, made $1.52/MWh on unseen prices (third test below). The first three trades tested on seven US markets all failed.

| Trade | Net, $/MWh | t-statistic | Without best 5 days |
|---|---|---|---|
| Forecast errors, day-ahead against real-time | 0.40 | 0.7 | -0.11 |
| Congestion between two locations | -0.84 | -1.3 | -1.38 |
| Winter stress, long scarcity | -2.91 | -0.4 | -11.69 |

Results of the first test. The first two rows cover January 2024 to 23 June 2025. The winter row covers 177 cold days from 2021 to 2025.
The rules in `rules.md` were written before results were seen, and later amendments are recorded there. `rules-first-round.md` holds three earlier price-only rules, which also failed.

## Third test: selective day-ahead selling

About 250 versions were compared on prices to June 2025. One was fixed in `rules-third-test.md` and scored once on 24 June 2025 to 19 December 2026.

| Market | Search period, $/MWh | t | Unseen, $/MWh | t |
|---|---|---|---|---|
| CAISO | 1.66 | 4.4 | 1.52 | 4.4 |
| SPP | 2.03 | 4.2 | 0.11 | 0.2 |
| NYISO | 0.54 | 0.9 | 0.34 | 0.5 |
| ISO-NE | 0.83 | 1.2 | 0.37 | 0.4 |
| ERCOT | 1.66 | 3.0 | 0.26 | 0.4 |
| MISO | 0.52 | 1.3 | 0.83 | 1.1 |

The four-market test (CAISO, ERCOT, ISO-NE, MISO) made $0.96/MWh, t 3.2, with a profit in all four markets and $0.82 without the best five days: passed on the corrected scoring below. The SPP test (`rules-spp-test.md`) failed. California is the only market with a clear result alone, and it was singled out after scoring. California costs here are $0.75/MWh, higher than the $0.50 fixed in the rules, after checking the operator's published charges.

### Correction, 25 December 2026

`search3.py` checked the wrong number of arguments and `third.py` loaded `D.parquet`, which has no weather inputs after 27 February 2026, instead of `Dfull.parquet`. The fault was found while checking that the live job reproduces past offers. The rule, settings and dates are unchanged.

| Unseen period | First scoring, $/MWh | t | Corrected, $/MWh | t |
|---|---|---|---|---|
| Four markets | 0.81 | 1.8 | 0.96 | 3.2 |
| to 27 February 2026 | 0.83 | 1.5 | 0.80 | 1.6 |
| March to December 2026 | 0.78 | 0.9 | 1.07 | 2.9 |
| CAISO at $0.75/MWh | 1.38 | 3.3 | 1.52 | 4.4 |
| SPP | -0.37 | -0.4 | 0.11 | 0.2 |

Filling the missing 2021 inputs with medians, as the search did, gives $1.01/MWh, t 3.5, for the four markets.
This is a second scoring of the same prices, so it is weaker evidence than a first one.

Order: `pull_*.py`, `ercot_hubs.py`, `mk_new.py`, `mk_spp.py` build prices. `dfull.py` builds weather inputs. `search1.py` to `search4.py` are the search. `third.py` and `third_score.py` run the main test, `third_spp.py` the SPP test, `caiso.py` the California checks and `export_strategy.py` the page data.

## Second test

The load-error rule was rewritten for ERCOT and New England, fixed in `rules-second-test.md`, and scored once on 24 June 2025 to 19 December 2026.
It made $1.13/MWh, t 1.1, and -$0.07 without the best five days: failed.
`ercot_spp.py` and `isone_hub.py` build the later prices, `second_score.py` scores the rule and `premium.py` measures the New England day-ahead premium.
Later prices come from `www.ercot.com` (report types 13060 and 13061, saved to `/tmp/us/ercot/`) and `www.iso-ne.com`.

## Run order

1. `pull_gfs.py` downloads NOAA GFS forecasts from the public `noaa-gfs-bdp-pds` bucket.
2. `panel.py` builds hourly prices, demand and generation.
3. `features.py` turns the weather grids into inputs for each market.
4. `models.py` runs the forecast-error and winter tests.
5. `paths.py` runs the congestion and battery tests.
6. `extra.py` splits load errors into predicted and unpredicted parts.
7. `map.py` and `export.py docs/us/data` write the page data.

The scripts read and write under `/tmp/us/`. Raw files are not stored here. Download them first:

- prices to `/tmp/us/lmp/` from `https://www.eia.gov/electricity/wholesalemarkets/csv/`
- grid monitor files to `/tmp/us/eia930/` from `https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/`
- Henry Hub daily spot to `/tmp/us/hh.xls` from EIA (model input only, not republished here)
- state outlines (`us-atlas` npm package) to `/tmp/us/map/`

## Known limits

- Missing inputs in 2020 and 2021 training rows are filled with the median of the whole sample. No test row needs this fill.
- Operator day-ahead demand forecasts come from EIA grid monitor filings. Their publication time is not confirmed.
- Prices to 23 June 2025 have now been seen. The second test used ERCOT and New England prices to 19 December 2026, so a further test there needs prices after that date.

## Live paper trade

`live/live.py` runs daily from `.github/workflows/us-power.yml` under the rules in `rules-live.md`. It scores finished days, then records the next day's offers in `live/results/offers.csv` before the market closes. `live/results/daily.csv` holds one row a day.
`live/fit_inputs.py` and `live/fit_models.py` fitted the saved models once, from the files the backtest left in `/tmp/us/`. They are not part of the daily job.
Rebuilding six past days with the daily job gave the same decision as the backtest in 286 of 288 hours, given the same demand, wind and solar forecasts. The other two were at prices next to the limit.
The EIA demand file has been a day older at bidding time than the backtest assumed on both days checked (25 and 26 December 2026), so live days are marked. Rerunning the backtest with demand, wind and solar outturns one day older gave $1.49/MWh, t 4.3, for CAISO on the unseen period (against $1.52, t 4.4), and $0.89/MWh, t 2.9, for the four markets.
`python us-power/live/live.py --dry-run` prints the offers and saves nothing.
