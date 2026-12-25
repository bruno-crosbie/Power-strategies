# Five US power and gas ideas: rules fixed before scoring (25 December 2026)

Each version was chosen by the highest t-statistic in its search period. The unseen periods below had not been opened when this file was committed.

| # | Idea | Versions compared | Version fixed | Search period (net, t) | Unseen period |
|---|---|---|---|---|---|
| 1 | Texas reserves: sell day-ahead reserve with no plant behind it, buy it back in real time | 12 | all five products, offered at $1/MW or more, 0.1 MWh of day-ahead energy bought per MW as a spike hedge | 5 Dec 2025 to 31 Mar 2026 (+$2.07/MW, 1.9) | 1 Apr 2026 to last price in Dec 2026 |
| 2 | Neighbour price: New York's day-ahead price at the shared border is posted near 09:34, before New England bids close at 10:00 (now 10:30). It sets a fair price for the New England hub | 24 | fair = New York price + 60-day mean gap to New England real-time; sell only, when day-ahead is 5% above fair | 2021 to 2023 and 1 Jan to 23 Jun 2025 (+$0.64/MWh, 0.9) | 2014, and Jan 2017 to Sep 2020 |
| 3 | Gas-day seam: hours before 10:00 burn yesterday's gas, later hours burn today's. When New York's day-ahead price jumps, bidders may price the whole day on the new gas | 12 | November to March; New York daily mean moves more than 30%: up, sell hours 0-9 and buy 10-23 at the hub; down, the reverse | as idea 2, winters (+$4.04/MWh, 1.8) | winter days in the idea 2 period |
| 4 | Fear memory: day-ahead buyers overpay just after real-time spikes and underpay after a calm | 18 | New York, 11 zones; spike index, 3-day half-life, known to two days before; top 10% of past year sell, bottom 10% buy, hours 7-22 | Jul 2021 to 23 Jun 2025 (+$3.30/MWh, 2.5) | Jan 2006 to Sep 2020 |
| 5 | Weekend gas package: Friday's Henry Hub price covers three or more days and may be cheap because weekend demand is low | 10 | buy the package before gaps of four or five days, resell at the next trading day's price | 1997 to 2011 (-$0.006/MMBtu, -0.1) | 2012 to Dec 2026 |

Costs: $0.50/MW on Texas reserve and $0.50/MWh on its hedge, $1/MWh per leg on New England and New York trades, $0.05/MMBtu on gas (spread plus parking). These are assumptions.

Pass marks, all required:
- t above 2 on daily profit (Newey-West, 5 lags, days without a trade count as zero)
- profit without the best five days
- profit in both halves of the unseen period
- idea 2 only: more profit per MWh than selling every hour, because a New England day-ahead premium is already known

With 20 ideas tested across the project at once, a t-statistic above 3.0 is needed for 5% confidence after allowing for the number of ideas. A t between 2 and 3 is a lead, not proof.

Reported but not pass marks: double cost, results by year, and ideas 2 and 3 on 24 Jun 2025 to Dec 2026, where the hub prices were used by earlier tests.

Limits known in advance:
- Ideas 2 to 4 are scored on years earlier than the search years. The prices are unseen, but the markets were different, so a pass would still need a forward log.
- Idea 5 did not pay in its search period, so a pass is not expected. New England 2015, 2016 and 2024 are missing from the files used.
