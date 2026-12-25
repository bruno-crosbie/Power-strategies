# New York desk: zonal virtuals

Two strategies from one forecast, frozen 25 December 2026. `strategy.py` holds both.

- **A `ny_zone_hour_book`**: virtual supply or virtual load at any of the 11 zones in any hour.
- **B `ny_congestion_neutral`**: the same forecast with net MW at zero in every hour (up to 7 MW from rounding), so it earns only on congestion and losses.

They share a forecast (daily profit correlation 0.59 in 2023-24), so they are not independent evidence.

## Why it should pay
Day-ahead prices miss real-time prices by small amounts that repeat by zone, hour and type of day. Day-ahead is hourly; real-time is 5-minute dispatch, so morning and evening ramps, interface limits and marginal losses price differently. The bias moves with load shape, price level and the state of Central East, West and Long Island congestion.
This reading of the cause fits the attribution below but was not tested directly. The monitor's report text I could reach did not cover virtual profits.
The other side is load and generation that hedge day-ahead at the ISO's hourly schedule, and residents of a zone who cannot bid small zone-hour differences away without paying fees on both legs.
One zone-hour is worth little. The profit comes from holding 264 small positions a day, sized by their joint risk. An untimed premium rule on the same zones failed in earlier work.

## Rule
1. Target: day-ahead minus real-time price, 11 zones x 24 hours, clipped at +/-150 for fitting only. Profit uses unclipped prices.
2. 17 inputs per zone-hour, scaled by the 7-day day-ahead price level: decayed means (half-lives 10, 40, 600 days), neighbouring hours, weekday/weekend bias, D-1 overnight real-time bias, and zone-hour slopes (half-life 300 days) on the Central East, Long Island and West day-ahead spreads, load forecast level, zonal share and hourly shape, and price level.
3. One pooled generalised least squares fit across all zone-hours, refitted daily, half-life 1,500 days.
4. Maximise forecast profit less a hurdle of twice the cost, less a risk penalty (covariance half-life 180 days, off-diagonals halved). Cap 50 MW per zone-hour, whole MW. Forecast volatility before the hurdle: $20,000 a day (A), $15,000 (B).
5. All bids are price-taking quantities. Nothing uses the auction being bid into.

## Timing (deadline 05:00 on D-1)
| Input | Posted |
|---|---|
| Day-ahead prices for D-1 | about 09:33 on D-2 (P-2A index) |
| Real-time hourly prices for all of D-2 | 23:57 on D-2 (P-4A index) |
| Real-time hours 00-03 of D-1 | the index shows posting through the day; taken as just after 04:00 on D-1 |
| Load forecast file named D-1, second day | about 07:10-07:40 on D-2 (P-7 index) |

Index pages: https://mis.nyiso.com/public/. The times are those shown in December 2026 and are assumed for earlier years. The deadline is in Services Tariff section 4.2.1.1. The forecast file named D is posted after the deadline and is not used.
Archives hold corrected prices. A live trader would sometimes have seen uncorrected ones.

## Costs
- Rate Schedule 1 for virtuals: $0.0862 (2020), $0.1066 (2023), $0.1333 (2024) per cleared MWh, from NYISO's yearly postings. **I could not find the 2025 or 2026 rate.**
- Virtual supply also pays a share of day-ahead guarantee payments when load is under-forecast (NYISO "Virtual Trading Settlements"). NYISO gives no $/MWh figure.
- Charged here in every year: **$0.17 virtual load, $0.30 virtual supply**. The $0.17 allows for a higher rate and FERC fees; the extra $0.13 on supply is my estimate, not a published number.
- Check on that estimate: all internal day-ahead guarantee payments were $14.6m in 2024 and $45.7m in 2022 (P-45 report). Only part of that is chargeable to virtual supply.
- Not charged: credit collateral and price impact.

## Search-period results (desk.score, 2004-2024)
| | A | B |
|---|---|---|
| Net, $m | 59.6 | 27.0 |
| Net per MWh | 2.37 | 1.59 |
| t | 20.0 | 16.6 |
| Worst day | -$1.14m | -$0.21m |
| 2022-24 net per MWh, t | 2.49, 5.5 | 1.68, 5.4 |
| 2023-24 net per MWh, t | 1.66, 4.1 | 1.03, 4.1 |

Net by year, $000:

| Year | A | B |
|---|---|---|
| 2004 | 4,249 | 1,908 |
| 2005 | 6,165 | 3,183 |
| 2006 | 4,077 | 1,861 |
| 2007 | 3,666 | 1,533 |
| 2008 | 5,028 | 2,842 |
| 2009 | 1,750 | 882 |
| 2010 | 1,570 | 744 |
| 2011 | 1,998 | 384 |
| 2012 | 2,563 | 638 |
| 2013 | 4,268 | 1,750 |
| 2014 | 3,552 | 1,216 |
| 2015 | 2,102 | 1,212 |
| 2016 | 1,901 | 612 |
| 2017 | 1,190 | 627 |
| 2018 | 1,687 | 1,015 |
| 2019 | 1,043 | 624 |
| 2020 | 1,425 | 599 |
| 2021 | 3,637 | 1,916 |
| 2022 | 4,945 | 2,430 |
| 2023 | 1,104 | 554 |
| 2024 | 1,672 | 440 |

## How it was chosen
- 41 named runs in `trials.csv`, a few of them repeats, stress checks or diagnostics. Inputs and settings were picked by comparing 2005-09, 2010-15 and 2016-21, so those years are flattered.
- A's design was fixed on data to 2021, then run on 2022-24.
- 2022-24 is not untouched. After A's result I ran three net-exposure penalties, B, and two staleness checks on it. B was built after seeing A lose $1.1m on 24 December 2022; its settings follow A's hurdle rule.
- The A penalties (kap100, kap900, kap1e5) were dropped: they did not cut the tail enough for the profit lost.

## Attempts to break it
- Leak test: scrambling everything after the 05:00 deadline for 4 July and 16 August 2023 left all orders up to those days unchanged, as did cutting the data on 10 July 2023.
- Without any D-1 real-time prices, A 2022-24: t 4.4. With every input a day older: t 2.8, and 2.1 on 2023-24. The signal decays with age, as a real one should.
- Price impact of $1/MWh per 50 MW on each leg: A t 3.9 on 2022-24 but **2.2 on 2023-24**. The impact figure is an assumption.
- In 2022-24, every zone made money before costs, and 22 of 24 hours did.

## Limits and capacity
A clears about 2,300-2,800 MWh a day, B 1,300-1,900. NYISO allows up to 999 MW per virtual bus and three buses each way per zone, so bids are legal at this size. Impact is the real limit; I would not go beyond 50 MW per zone-hour without live evidence.
A can be net long or short by up to 550 MW in an hour, which is what cost $1.14m on 24 December 2022 (winter storm Elliott), about a year of 2023-level profit.

## What would break it
- Another scarcity event while A is net virtual supply.
- More competition: gross per MWh fell from about 3-4 in 2004-08 to 1.2-2.1 in most years since 2016.
- Rule changes such as new reserve requirements or shortage prices, until the fit catches up.
- Higher uplift on virtual supply than assumed.

## My estimate of passing the locked test
A about 60%, B about 60%, strongly linked. The usual way to fail is t below 3.2, from one bad scarcity day (A) or thinner spreads (B).

## Running it
`fetch(start, end, dir)` always reaches back to 2002 because the fit needs the history (828 monthly files to 2024). `run` took 40 seconds and 1.4 GB for two years with other desks idle, longer when the machine is busy. If the 2025-26 load forecast files changed column names, `_parse` will stop with an error instead of trading blind.
