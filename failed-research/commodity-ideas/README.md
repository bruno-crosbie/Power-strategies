# Five wider commodity ideas

## Summary
Five ideas were coded and tested. One passed all three marks on unseen data; four were rejected. The rules and pass marks were committed before any result was calculated (`RULES.md`).

| Idea | Versions | Training t | Unseen dates | Unseen profit after costs | Unseen t | Costs doubled | Without best days | Verdict |
|---|---|---|---|---|---|---|---|---|
| Petrol pulls corn | 12 | -0.42 | 2015 to Mar 2024 | +47.8% (5.2% a year) | 2.87 | +44.6% | +31.6% | Passed, not proven |
| Brazil sugar or fuel | 12 | -0.14 | 2015 to Mar 2024 | -0.8% | -0.08 | -2.4% | -7.4% | Rejected |
| Feedlot storms | 12 | 1.23 | 2015 to Mar 2024 | -11.3% | -0.94 | -12.3% | -18.5% | Rejected |
| Atlantic diesel | 12 | -1.66 | 2015 to Mar 2024 | -5.1% | -1.05 | -10.6% | -11.4% | Rejected |
| California carbon auctions | 9 | 1.32 | Feb 2019 to Nov 2026 (32 auctions) | -38.7% | -1.19 | -48.3% | -54.8% | Rejected |

Profits for the first four ideas are sums of daily returns at a 10% yearly volatility target. The carbon figure is the sum of unscaled trade returns, so its size is not comparable.

![Unseen results](results/unseen.png)

## Petrol pulls corn
Position: corn against soybeans, by the estimated ethanol plant margin compared with its last 500 days.

Evidence for:
- Profit was positive in every calendar year from 2015 to 2024.
- 2015 to 2019 and 2020 to March 2024 each give a t-statistic of about 2.0.
- Petrol alone gives 2.26. Corn's cheapness alone gives -0.29, so the result is not simple price reversal.
- Trading a week later still gives 2.54.

Evidence against:
- The same rule lost money in training (2006 to 2014), with -13.6% in the 2012 drought year. All 12 versions lost in training.
- Over 2006 to 2024 as a whole the t-statistic is 1.69.
- Against wheat, instead of soybeans, the unseen t-statistics fall to between -0.02 and 0.95.

These checks were made after the unseen score and are descriptive only (`diagnose.py`). The unseen period is now used. A clean second test needs corn, soybean and petrol futures from April 2024 onwards.

## Limitations
- Futures data ends 28 March 2024. Rights to the underlying prices are uncertain, so no prices are stored here.
- NOAA weather is assumed known one day later.
- The carbon index is a published average, not a price that can be dealt on. The 0.15% cost per side is an assumption.
- The author of the rules knew the broad market history of 2015 to 2024, so "unseen" means unseen by the code.

## Running
Set `FUTURES_DIR`, `WEATHER_PKL` and `GHG_DIR`, then run `train.py`, `test.py`, `carbon.py train`, `carbon.py test`, `diagnose.py`, `chart.py`.
