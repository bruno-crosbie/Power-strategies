# UK supports energy bills, a harder-right EU does not

Event study of 35 dated events from 2017 to 2026 (31 traded). `RULES.md` and `events.csv` were committed before any profit was calculated.

## Result
The main trade (sell gilts and buy bunds, buy FTSE 250 and sell Euro Stoxx 50) passed one of five marks. Mean net return +0.13% a trade, p = 0.18; unseen 2024 to 2026 -0.19%.

| Leg | Trades | Mean net | p | Unseen mean |
|---|---|---|---|---|
| Main trade | 31 | +0.13% | 0.18 | -0.19% |
| Rates | 31 | +0.45% | 0.17 | -0.03% |
| Rates, support events only | 16 | +1.19% | 0.03 | not scored |
| Shares | 31 | -0.19% | 0.43 | -0.34% |
| Sterling | 16 | +0.53% | 0.17 | +0.84% |
| Gas, NBP against TTF | 16 | -0.62% | 0.21 | -0.46% |
| Suppliers, Centrica against E.ON | 16 | -0.55% | 0.78 | -1.07% |

Returns are per 20-day trade, scaled to 10% yearly volatility. September 2022 made +12.7% of the +19.0% total on the rates leg's support events, and that window contains the September 2022 mini-budget.

## Limits
Few events; 2022 was known beforehand; 19 event dates are from memory (marked `no` in `events.csv`) and one is confirmed only to the month; prices are unofficial copies. NBP is taken as USD per MMBtu, which puts its median ratio to TTF near 1.

## Run
`python study.py DATA_DIR`, then `python chart.py`. The price files are private and are not stored here.
