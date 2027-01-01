# Long-memory GB model: paper trade rules

Fixed on 1 January 2027, before the first order. Nothing is sent to an exchange.

- **Strategy.** `entries/long_memory` for the auction, `entries/long_memory_block` for the revision. Settings unchanged. Position limit 10 MW. Models refit on the first of each month.
- **Auction orders** are recorded between 09:15 and 09:50 UK time the day before delivery. A file finished later is not saved. After the first order day, a day without orders counts as zero.
- **Revisions are rebuilt after the day** from forecasts and outcomes by their publication time, as in the reference paper trade. The first result for a day is kept and never remade.
- **Books.** `block`: one revision volume for each four-hour block, filled at the auction price plus the block's mean move to the index. The verdict is on this one.
  `hourly`: revision by hour at the market index, the backtest's first assumption. `auction`: no revision.
- **Comparison.** The reference is the combined strategy's own paper trade (`mega/live/ledger.csv`, book `both`) on the same days. It is filled by hour at the index, so the like-for-like comparison is with `hourly`.
- **Score.** Latest settlement run. GBP 0.50/MWh in the auction, GBP 1.00/MWh within the day, own impact from `mega/impact.csv`.
- **Stop.** A fall of GBP 50,000 from the highest point, or a rule that makes a trader's contracts net to zero.
- **Readings.** First after 60 days of orders. Verdict after 12 months: pass if `block` has t of 2 or more and profit at double cost, and `hourly` beats the reference.
