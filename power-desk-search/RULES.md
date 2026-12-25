# Power desk search: rules fixed before any result (25 December 2026)

Several analysts search different power markets in parallel. Each hands in frozen strategies. The lead scores each frozen strategy once on data no analyst has downloaded.

## Data split
- US markets: search period ends 31 December 2024. Locked period: 1 January 2025 to the latest date in December 2026.
- GB: search period ends 31 December 2025. Locked period: 1 January 2026 on. GB prices in 2026 were used by earlier project models, so a GB pass is weaker evidence.
- California, Texas and New England hub prices in the locked period were used by earlier project tests of other rules. Node-level prices, auction results for transmission rights and next-day broker prices have not been used by any earlier test.
- Downloads go through `common/desk.py`, which refuses locked dates and logs every request.

## Pass marks on the locked period, all required
1. t-statistic of 3.2 or more on daily net profit (Newey-West, 5 lags; monthly profit, 1 lag, for monthly auctions). This is 5% confidence after about 70 tests: 35 earlier failures plus up to 35 strategies here. If more than 35 are scored the mark rises.
2. Net profit after costs, and still a profit at double costs.
3. Profit without the best five days (best month for monthly auctions).
4. Profit in both halves of the period.
5. Leak test: trades must not change when later data are removed.

A t between 2 and 3.2 is reported as a lead, not a pass. Every version compared in the search is counted and reported. No strategy is scored twice after a change; a changed strategy counts as a new one and the result is marked as seen.

## Trade realism
- Only orders a financial participant, or a stated asset owner, may legally submit at that location and time.
- Inputs must have been published before the order deadline, with a source for the time.
- Offers must be sendable: a price-taking quantity or a price-quantity curve fixed before the auction. Sizing on the auction's own result is a leak.
- Costs use published market charges, with a source.

## Combined book (written after the individual scores, before the book was computed)
Every strategy scored is included, so no winner is picked. Desks: New York, MISO, New England, GB and California.
- Within a desk, each strategy is scaled to the same daily (monthly for auctions) profit volatility, measured on the last two search years, then averaged.
- Desks are scaled to equal monthly volatility on the same years and added. The scale is fixed for the locked period.
- MISO uses live nodes only, because orders at dead nodes cannot fill. GB joins in January 2026, when its locked period starts.
- Costs are as scored. Own price impact is excluded and is reported separately.
- The book is a description of what was found, not a new test. It has no pass mark.
