# Crack and spark spreads: rules fixed before testing

Written 25 December 2026, before any profit was calculated. Each rule has at most six versions. The version with the highest training t-statistic after costs is frozen in `results/frozen.json`, then scored once on the unseen period.

## Crack spread rules (A to F)
The crack spread is the price of refined products minus the price of crude oil, in $/bbl. The 3-2-1 crack is two barrels of petrol (RBOB) and one of diesel (heating oil/ULSD) against three of crude (WTI), divided by three.

- Prices: daily futures, own-contract daily changes (roll jumps removed). Contracts held are 2 to 3 months from delivery. Crude is often one delivery month earlier than the products, as when a refiner buys crude first.
- Training: January 1996 to December 2012. Unseen: January 2013 to 28 March 2024, where the price file ends.
- Signal read on Thursday's close; position changed at Friday's close. Weekly stock and refinery figures for the week ending on a Friday are used from the following Friday (published on the Wednesday or Thursday between).
- Position between -1 and +1, multiplied by 10% / (60-day volatility of the spread in $/bbl), so profit is quoted in % of capital at a 10% yearly volatility target.
- Costs per side, per barrel: half the bid-offer spread plus commission from the price source's cost table. Charged on every position change, and on both sides of every roll of each leg.

| Rule | Reason it might work | Position | Versions |
|---|---|---|---|
| A Stretched margin | High margins bring more refining, low margins bring run cuts | Against the crack's z-score | Average over 250 days, 500 days, or same season in the last 5 years; both directions or buying only |
| B Tight tanks | Low product stocks give holders of the spread a premium | Long when stocks are below the 5-year seasonal average | Stock level or its 4-week change; 3-2-1 with total stocks, or each product with its own stocks |
| C Crack curve | A near crack above the far crack pays the holder as time passes | Long when near is above far | Raw or season-adjusted; 20 or 60-day average |
| D Petrol against diesel | Relative scarcity between the two products | Long petrol, short diesel by signal | Relative stocks; relative curve; both; price gap reversal |
| E Crack trend | Refinery outages and demand shifts take months to work through | With the past change | 60, 120, 250 days, or the average of the three |
| F Refinery runs | Heavy runs lead to more product and lower margins | Against utilisation relative to its 5-year seasonal average | 1, 4 or 13-week average |

## Spark spread rules (G and H)
The spark spread is the power price minus the cost of the gas needed to make it. The clean spark spread also takes off carbon cost.

**G Expensive next-day power (US).** Buyers may overpay for next-day peak power when it is dear against gas. ICE next-day peak contracts (EIA daily file) for PJM West, New England and Southern California. Profit is contract price minus the grid operator's settled peak average (real-time for PJM, day-ahead for the other two).
- Signal: power price divided by the previous Henry Hub gas price, compared with its median over the previous 60 trades. Sell when above by the threshold; the two-way versions also buy when below.
- Versions: threshold 0%, 10% or 25%; sell only or two-way. Cost $0.50/MWh.
- Training: November 2020 to 23 June 2025. Unseen: 24 June 2025 to 19 December 2026, New England and Southern California only.

**H Gas cost anchor (GB).** Gas plant sets the GB price in many hours, so a day-ahead price far from gas plant cost may move back by delivery. Limit orders in the N2EX day-ahead auction, closed at the intraday index (MID).
- Gas plant cost: National Gas SAP two days before delivery / 49.1% efficiency + carbon (UK ETS price + £18/t support) x 0.184 / 49.1%. UK ETS is the published yearly average.
- Signal: day-ahead price minus gas plant cost, compared with the same hour's average over the last 30 days. Sell when above by the threshold, buy when below.
- Versions: threshold £10, £20 or £40/MWh; two-way or buy only. Cost £1/MWh.
- Training: January 2022 to December 2024. Unseen: January 2025 to December 2026.

## Changes made after the first training runs, before any unseen score
1. **Price data.** The first training runs used snapped prices from the pysystemtrade files. Two faults were found: the crude series rolled only twice a year before 2015, and from about 2009 (petrol) and 2012 (diesel) prices were not taken at the settlement time, so product and crude moves were out of step. All crack prices were rebuilt from EIA's NYMEX settlement prices for contracts 1 to 4. The pysystemtrade file is kept only to fill petrol before October 2005 and diesel gaps before 2008. The unseen period uses EIA prices alone and ends 5 April 2024.
2. **Contract held.** Delivery two calendar months ahead for all three legs, rolled at the first close of each month.
3. **Rule I added: always long the 3-2-1 crack.** One version. The training data showed that holding the crack paid, so it is scored as a rule and used as the benchmark for the others.

## Pass marks on unseen data (all needed)
1. t-statistic after costs of at least 2.0 (Newey-West, 10 lags, daily profit).
2. Profitable with costs doubled.
3. Profitable without its best 5 days.
4. Profitable in both halves.
5. Training t-statistic above zero.

Nine rules are scored, so luck alone gives a best t-statistic of about 2.5 one time in twenty. A pass between 2.0 and 2.5 is reported as promising, not proven.

## Not a test: value of a gas plant
A GB gas plant is a strip of options on the clean spark spread. Its 2022 to 2026 day-ahead income, and the extra from re-deciding against the intraday price, are measured with the same costs. This is income from owning or renting plant, not a trading edge.

## Data already used
Earlier work in this project used petrol and heating oil futures to March 2024 (petrol to corn, Atlantic diesel), GB prices for 2025 and 2026, and New England and California prices to December 2026. "Unseen" here means not seen by these rules. The broad market history was known to the author.
