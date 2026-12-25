# Second phase: rules fixed before opening any new data (25 December 2026, 23:00)

The first phase asked one question of each strategy: does it pass on 2025-26? Two years is a short test. With two years of data, a strategy that
earns a true annual Sharpe ratio of 1 reaches a t-statistic of 1.4 on average and is almost always reported as a failure. "Missed the mark" and
"not profitable" are therefore different findings. This phase separates them.

## 1. Grades
Annual Sharpe ratio S has a standard error of about 1/sqrt(years). For each idea the search and unseen periods are pooled. The search
result is flattered by selection, so an upper limit from the pooled figure is on the generous side.
- **Disproved**: the upper 95% limit (one-sided) of the pooled Sharpe ratio is below 1.0, the least a desk is assumed to fund.
- **Not settled**: the interval still contains 1.0 and the unseen evidence does not support a profit.
- **Supported**: positive in every separate unseen period, and combined unseen t of 2.0 or more.
- **Passed**: meets the first-phase marks.
Order-of-fact failures (a fill that cannot happen, such as a disconnected node) stay failures whatever the t-statistic.

## 2. Older years as new unseen data
Frozen first-phase strategies are run, unchanged, on years before their search period. Nobody in this project has looked at those years for these rules.
- GB auction to cash-out: before 21 September 2021. New England rights: before October 2020. California rights: before September 2022,
  with the 2019 rule change reported separately. MISO: before 2018 if files exist.
- Changes allowed: only what the older file formats and charges force, such as a missing input. Each is written down before profit is computed.
- One score each. Family of up to eight tests: mark t of 2.5 (one-sided 5%, eight tests).
- Caution to state with every result: older markets were less competitive, so a profit there shows the effect was real, not that it still pays.

## 3. New or changed strategies
- Search period, US: to 31 December 2024. New markets (SPP, MISO, New York and Texas rights auctions): 2025-26 prices of those auctions stay locked.
- 2025-26 prices already used by the first phase are "used". A changed version may be shown on them, marked as used, and cannot pass on them.
- Every comparison is counted. The mark for a new locked test rises to t of 3.3 (about 100 tests in total).
- Other marks as in ../RULES.md: double cost, without best days, both halves, leak test.

## 4. Depth required for each strategy that is kept
Cause of the profit and who pays; profit by year, season, hour and place; every input removed in turn; settings moved around the chosen
point; delay and data-revision tests; costs from published charges; own price impact from real bids where published; size against profit;
worst days and what caused them; correlation with the other strategies; what would make it stop, and a stop rule fixed in advance.
