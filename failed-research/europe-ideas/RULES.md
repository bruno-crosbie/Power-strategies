# Rules fixed before the unseen data was scored

Written 2026-12-25, before any idea was scored on any period. 1 MW per trade. All times are Central European local time.

**Development period:** 2021 to 2024 (idea 3: 2019 to 2024). The version with the highest development t-statistic is chosen.
**Unseen period:** 2025 (idea 3: January 2025 to the end of the price file, about May 2026). Scored once, chosen version only.
**t-statistic:** mean daily net profit over its Newey-West standard error, 5 lags, on days with a trade.
**Costs:** EUR 3/MWh on trades settled at the imbalance price; EUR 0.05/MWh each way on TTF gas futures.

**Pass marks (20 ideas are being tested across four threads):**
- Edge: development net profit above zero, unseen net profit above zero and unseen t of 2.8 or more (about 0.05/20, one-sided).
- Lead: the same with unseen t from 2.0 to 2.8.
- Cut: anything else.

Ideas 1, 2, 4 and 5 trade in the day-ahead auction, which closes at 12:00 the day before, and settle at the imbalance price.
A long position receives the price for surplus and a short position pays the price for shortage.

| # | Idea | Rule | Versions |
|---|---|---|---|
| 1 | Switched-off sunshine (Netherlands). Wind and solar owners switch off when the day-ahead price is negative, and too many do so, which leaves the grid short | Buy with a price limit L, so it trades only when the auction clears at or below L | L = 10, 0, -10, -30 (4) |
| 2 | Swiss early opinion (Switzerland to France). The Swiss auction closes at 11:00 and publishes from 11:10, an hour before the French one closes. A French price far from the Swiss one is more likely to be wrong | Buy France at a limit of Swiss price - X, sell at a limit of Swiss price + X, same hour | X = 5, 10, 20, 40; buy, sell or both (12) |
| 3 | Gas-hour breadth (nine power markets to TTF gas). When more hours in more countries clear above the fuel cost of a gas plant, more gas is being burned than the gas market expects | b = share of zone-hours in the latest auction priced above k x previous TTF close. Signal = 7-day mean minus 28-day mean, over its trailing 250-day standard deviation. Buy above +q, sell below -q, enter at the close, hold H days | k = 2.0, 2.5; q = 0.5, 1; H = 1, 5 (8) |
| 4 | Tired reactors (France). Reactors turned down at midday are slow to return, so evenings run short | Dip = highest nuclear output 05:00-10:00 minus lowest 11:00-17:00, two days before delivery. If the dip is above its trailing 365-day quantile Q, buy the evening hours | Q = 0.70, 0.85, 0.95; 18:00-21:00 or 19:00-23:00 (6) |
| 5 | Cornered grid (Germany to Netherlands). When the Dutch price separates from the German one the border is full, so Dutch shortages cannot be covered from Germany | Gap = Dutch minus German day-ahead price in the same hour of the day before (or the 3-day mean). Buy if above X, sell if below -X | X = 2, 10, 25; 1 or 3 days (6) |

36 versions in total. The direction of every trade is set by the reasoning, not by the data.
