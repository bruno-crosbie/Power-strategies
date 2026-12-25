# Crack and spark spreads

## Summary
Nine rules were tested: seven on the crack spread and two on the spark spread. One passed all five marks. Buying the 3-2-1 crack when it is below its one-year average made 2.3% a year after costs from 2013 to April 2024, at 4.1% volatility (t 2.16). It is classed as promising, not proven: with nine rules tested, a t-statistic of about 2.5 is needed to rule out luck, and most of the return may be the ordinary reward for holding the crack. Free data is sufficient for crack spreads. For spark spreads, no free forward power price history was found, so only day-ahead trades could be tested.

Rules and pass marks were committed before testing (`RULES.md`), and versions were frozen before the unseen data was scored.

![Unseen results](results/unseen.png)

## Results on unseen data, after costs
| Rule | Version | Training t | Unseen t | Unseen profit | Costs doubled | Without best 5 days | Result |
|---|---|---|---|---|---|---|---|
| A Buy the crack when low | 250-day average, buy only | 1.15 | 2.16 | +25.9% | +22.8% | +17.6% | Passed, not proven |
| I Always long the crack | one version | 2.29 | 1.58 | +58.1% | +49.8% | +37.2% | Failed (t below 2) |
| D Petrol against diesel | relative stocks | 1.44 | -0.07 | -1.3% | -5.4% | -17.1% | Failed |
| F Refinery runs | 4 weeks | -0.20 | -0.23 | -3.8% | -8.1% | -12.2% | Failed |
| E Crack trend | 250 days | 1.14 | -0.34 | -6.7% | -11.4% | -21.0% | Failed |
| B Tight tanks | stock level, by product | -1.40 | -1.21 | -33.9% | -41.1% | -54.0% | Failed |
| C Crack curve | seasonal, 20 days | 0.66 | -1.30 | -24.6% | -29.2% | -35.4% | Failed |
| G Sell dear next-day power (US) | any amount above median | 0.71 | -0.02 | -$0.01/MWh | negative | negative | Failed |
| H Gas cost anchor (GB) | £40/MWh, two-way | 1.86 | 1.42 | +£4.16/MWh | +£3.16/MWh | negative | Failed |

Crack rules: January 2013 to 5 April 2024, sum of daily returns. Full positions are sized to 10% yearly volatility; rule A is often flat or part-invested. G: June 2025 to December 2026. H: January 2025 to December 2026.

## Rule A in detail
For:
- Profit was positive in every calendar year from 2013 to 2024 except 2018 (-1.1%).
- Averages from 125 to 500 days all give an unseen t-statistic between 1.96 and 2.40. A one-week delay gives 2.20.
- The reason is physical: at low margins refiners cut runs, which supports margins. High margins do not fall in the same way, since spare refining capacity is limited. Selling when high removed the profit (t 0.49).

Against:
- Compared with always holding the crack, the extra return was 1.3% a year (t 1.37). In training it was zero.
- The profit came from petrol (t 2.04), not diesel (t 0.39).
- After April 2024 only spot prices are free. On those, the rule was flat to December 2026 (+1.5% in total, t 0.36). Spot profit is only a rough guide: its weekly correlation with futures profit was 0.61.

These checks were made after the unseen score and are descriptive only.

## Value of a GB gas plant
Not a trading edge: this is the income from owning or renting 1 kW of 49.1% efficient plant, sold day-ahead, with a £40/MW start cost.

| Year | Day-ahead income, £/kW | Extra from buying back intraday, £/kW | Average clean spark spread, £/MWh | Income from best 10% of days |
|---|---|---|---|---|
| 2022 | 268 | 24 | 22.1 | 40% |
| 2023 | 33 | 8 | -7.3 | 48% |
| 2024 | 20 | 3 | -8.1 | 72% |
| 2025 | 30 | 3 | -6.7 | 64% |
| 2026 (to 14 December) | 52 | 4 | -8.9 | 61% |

The average spread has been negative since 2023, but the plant still earned money because it runs only in profitable hours. A carbon price £20/t higher cuts 2026 income to £38/kW; £20/t lower raises it to £74/kW.

## Data available
| Data | Source | Period | Limits |
|---|---|---|---|
| Crude, petrol, diesel futures (contracts 1 to 4) | EIA | crude 1983, diesel 1980, petrol Oct 2005, to 5 Apr 2024 | Stopped in April 2024 |
| Crude, petrol, diesel spot | EIA | to December 2026 | Not tradable prices |
| Petrol futures before October 2005 | `robcarver17/pysystemtrade` | 1985 on | Licence of underlying prices uncertain; prices after about 2009 not taken at settlement |
| Refinery runs, product stocks | EIA weekly | 1990 to December 2026 | None |
| US next-day peak power | EIA copy of ICE | 2014 to December 2026 | Five to eight hubs |
| US regional gas | EIA copy of ICE | 2014 to 2017 | Stopped in 2017; Henry Hub continues |
| GB day-ahead power | NESO | September 2021 on | Hourly |
| GB gas (SAP) | ONS | 2018 on | Daily average, weekly release |
| UK carbon | gov.uk | yearly averages | No free daily series found |
| German day-ahead power, TTF gas | public GitHub copies | 2019 and 2018 on | Not tested: no matching forward power price |
| GB or German forward power | none free | - | Needed for a true spark spread trade |

No raw prices are stored in this folder.

## Limitations
- Rule G compares power with Henry Hub gas, not the local gas price, so it measures the local spark spread poorly in New England and California.
- Rule G uses the day's average ICE price for both signal and trade. Rule H assumes auction limit orders fill at the auction price and intraday trades fill at the MID index.
- Rule H uses a yearly average carbon price, part of which was not known at the time. The 30-day comparison removes most of the effect.
- The crack uses US benchmarks only. European margins (gasoil against Brent) were not tested.
- Margins from 2022 to 2026 were unusually high, so later behaviour may differ.

## Running
Set `EIA_DIR` (EIA `.xls` files, named as in `crack.py`), `FUTURES_DIR` (pysystemtrade `data/futures`) and `DATA_DIR` (inputs named in `spark.py`). Then run `crack.py train`, `spark.py train`, `crack.py test`, `spark.py test`, `spark.py plant`, `diagnose.py`, `chart.py`.
