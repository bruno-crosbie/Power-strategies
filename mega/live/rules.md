# Combined GB strategy: paper trade rules

Fixed on 31 December 2026, before the first order. Nothing is sent to an exchange.

- **Strategy.** The settings of `../results/choices.json`, unchanged. Position limit 10 MW. Models refit on the first of each month, as in the backtest.
- **Auction orders** for every hour of the next delivery day are recorded between 09:15 and 09:50 UK time. A file finished after 09:50 is not saved.
  After the first order day, a day without orders counts as zero and is listed as missed.
- **Revisions are rebuilt, not recorded in advance.** The daily run works out each hour's revision after the day has ended, using only forecasts with a publication
  time at least 8.5 hours before the hour, and outcomes of hours that ended at least 10 hours before it. Outcomes are read later, so a value corrected
  by Elexon in the meantime can differ from the one seen at the time. The first result for a day is kept and never remade.
- **Solar forecast.** NESO opens the archive of a new year months late. Until then the forecast in force at each run is saved with its publication time, so a
  revision may use an older solar forecast than in the backtest.
- **Books.** `both`: auction and revision, the verdict is on this one. `auction`: the auction position held to settlement.
  `flat`: the auction position closed at the market index, the case where open positions are banned.
- **Score.** Auction price, market index and latest settlement run, restated as later runs arrive. GBP 0.50/MWh in the auction, GBP 1.00/MWh within the day,
  and own price impact from `../impact.csv`.
- **Stop.** A fall of GBP 50,000 from the highest point, or a rule that makes a trader's contracts net to zero.
- **Verdict.** After 24 months of orders. Pass: `both` has t of 2 or more, profit in both years and profit at double cost.
