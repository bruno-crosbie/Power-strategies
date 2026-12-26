# Forward paper test: GB auction to cash-out

**Amended 26 December 2026, before the first order.** The daily job is `../../live/live.py` and runs three books: `frozen`, `A` and `late`. Book B is dropped, because it needs older auction prices that cannot be stored in a public repository, and it did worse than `frozen` in 2026. The verdict was always on `frozen`, so the test is unchanged. Rules in force: `../../live/rules.md`. Text below about book B is kept as a record.

Frozen 25 December 2026. First orders are fixed on 26 December 2026 for delivery on 27 December. Code: `forward.py`. No setting may change during the test.

## Books
Four books run side by side at 1 MW maximum per hour.
| Book | Rule | Use |
|---|---|---|
| frozen | `auction_cashout` exactly as in the first phase | The verdict is on this book. It has the unseen record. |
| A | The same inputs and models with a graded curve | Challenger. It replaces `frozen` only if it earns more, with a higher t, at 10 MW at the verdict. |
| B | A trained on all data since September 2016 instead of 1,500 days | Second challenger, same condition. It won on 2023-25 but was worse than `frozen` in 2026 (used). |
| late | The frozen orders of the same hours seven days before | Control. It shows how much of the profit needs today's information. |

## Exact rule
1. **Models.** Refit on the first of each month on the last 1,500 days, ending two days before the month. Two ridge regressions (penalty 50) and three small boosted-tree models (150 trees, 8 leaves).
   Target: system price minus auction price, and the same with the mean of system price and market index, both divided by the 7-day auction price level and clipped at -1 and 1. The two model types have equal weight.
2. **Expected gain** is computed for each hour on a fixed grid of possible clearing prices, before the auction. It must hold at that price and at every lower price (buy) or every higher price (sell).
3. **Book frozen.** Buy 1 MW up to the highest price where the expected gain is over £2/MWh. Sell 1 MW from the lowest price where it is over £2. Cut size when that hour's price yesterday, or its 7-day mean, is above the 7-day level.
4. **Book A.** Volume rises in a straight line from zero at an expected gain of £1/MWh to full size at £4. Full size is 1 MW times the ratio of the past-year median spread to the current 120-day spread of system price minus auction price
   in that four-hour block, at most 1. Models are trained on the best available settlement price.
5. **Book B** is book A with training on up to 3,500 days. The older years use the inputs of the older-year test (`code/make_older.py`).
6. **All books.** No sales on a day whose forecast peak demand net of wind is in the top 3% of the past year. No order in an hour with a missing input. Positions are held to cash-out.
7. **Costs charged.** £0.50/MWh. Settlement on the best available run. The figures are restated when later runs arrive.

## Each morning (UK time)
| Time | Step | Source |
|---|---|---|
| by 08:55 | System price, imbalance volume, market index, generation to 08:00 | Elexon `system-prices`, `MID`, `FUELHH` |
| by 09:15 | Latest wind forecast, demand forecast (published at 13 and 43 minutes past the hour), embedded wind and solar forecast (30 minutes allowed after its run time) | Elexon `WINDFOR`, `NDF`; NESO embedded forecast archive |
| by 09:15 | Auction price for today, published the day before | NESO copy of the N2EX price. If it is late, use Nord Pool's page and record the change. |
| 09:15 | `DESK_UNLOCK=lead python forward.py orders <tomorrow>` writes the order file with the time | |
| **09:50** | N2EX hourly auction closes ([Nord Pool specification](https://www.nordpoolgroup.com/497dea/globalassets/download-center/rules-and-regulations/product-specifications-gb-18.04.23.pdf)). An order file written later does not count: score that day as zero. | |
| Next day | Compare fills with the published price | |
| Weekly | `python forward.py score` | Elexon `best-view-prices` |
The EPEX hourly auction closes at [09:20](https://epexspot.com/sites/default/files/2024-12/_Trading%20brochure%202024%20December%20%281%29.pdf). It is a different auction with a different price, so it is not used.

## Stop rule, fixed now
Stop the test, and any trading, on the first of these:
1. **Drawdown of £5,000 per MW** from the highest point of cumulative net profit. If the edge is as measured in 2023-26, this stops the test wrongly in 2.6% of years. If there is no edge, it stops it in 52% of the first year and 83% within two years (block resampling of daily profit, `results/stop_rule.csv`).
2. **After 12 months, net profit at or below zero.** With the measured edge the chance is 0.4%. With no edge it is 52%.
3. **A single day worse than -£3,000 per MW** (the worst so far is -£1,285 in 2023-26 and -£3,804 in the older years): pause and find the cause.
4. **A rule change**: any approved change that makes a trading party's contract volumes net to zero, brings in two imbalance prices, or puts BSUoS or another volume charge above £2/MWh on open positions.
5. Inputs missing on more than 10% of days in a quarter: pause.

## How long before a verdict
| True annual Sharpe ratio | Basis | Months for t of 2 with 80% chance | Months for t of 2.5 with 50% chance |
|---|---|---|---|
| 2.8 | search years | 12 | 10 |
| 2.0 | both unseen periods | 24 | 19 |
| 1.5 | allowance for more traders | 43 | 33 |
| 1.0 | least a desk would fund | 97 | 75 |

Verdict date: **26 December 2028**, 24 months. Pass: t of 2 or more on net profit of `frozen`, net profit positive in both years, positive at double cost, and higher than `late`.
Fewer than 24 months can stop the rule but cannot confirm it. Looking at the figures more often does not change the date.
