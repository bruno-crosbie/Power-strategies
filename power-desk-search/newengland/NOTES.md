# New England desk: small, price-limited FTR bids

Two frozen strategies, both monthly (score with `lags=1, best=1, freq="MS"`).

- `ne_ftr_book`: prompt-month orders (two rules) plus orders for later months of the year.
- `ne_ftr_forward`: only the orders for later months. It is part of the book, so the two are not independent (correlation 0.73).

## Why it pays, and who pays
New England sells what is left of the network every month, for the next month and for each later month of the year. The money raised goes to load; the congestion paid out also comes from load. Load does not set a reserve price, so any path nobody competes for goes at whatever the last bidder left.

- In 2020-24 FTRs outside the New York interface paid out about $101m for $72m of cost. The prompt auctions made most of it: +$3.2m, +$8.6m, +$4.0m, -$0.6m, +$5.0m by year. My totals match the market monitor's 2024 figures (purchase cost $33.8m, Roseton cost $23.0m, Roseton loss $6.8m).
- The later-month auctions are thin: five to twelve bidders per auction in the five product months I checked.
- Losers besides load are hedgers (Calpine, Citigroup and Dynegy lost in most years). A few specialists (MAG Energy, Transgrid Midwest) won every year.
- The New York interface (Roseton) is left out. Importers hedge there, they overpaid in 2022-24, but one line decides the result and 2021 went the other way by $10m.

## Exact rule
Auction for month M closes in M-1. Orders are source-to-sink buys, on-peak and off-peak separately.

1. **shadow** (book only): rank firms by the t-statistic of their own past prompt-month profit (payouts to M-2, at least 9 months, median of 15 or more buys a month, t above 1.5) and take the top four. Repeat the buys they were awarded in the auction for M-1. Limit = last price + 50% of its size + $5/MW.
2. **history** (book only): paths awarded to anyone in the last six prompt auctions, average payout over M-2 to M-13 above $10/MW, at most 3 of the 12 months negative. Limit = 75% of that average.
3. **forward**: rule 2 applied to each later month of the same calendar year, half size, at most 5 MW per path and month over all auctions.

Paths whose daily payouts over the past year have correlation above 0.7 count as one bet; only the best is kept. Size = $300 / max(12-month payout deviation, $20, half the last price), at most 10 MW.

## Timing
- Bids close between the 8th and the 19th of M-1 (earliest seen: 8 January 2026 and 8 October). Calendars: iso-ne.com 2020_ftr_auc_cal.pdf, 2026_ftr_auc_cal.pdf.
- Day-ahead prices are used only to the 5th of M-1.
- Results of the auction for M-1 are posted by the end of M-2 (same calendars; Manual M-06 section 3.2.2 requires posting before the first effective day). The result files carry customer names. M-06 states name publication explicitly only for the annual auction, so I am inferring that names were in the monthly file on the posting date.
- Leak test: orders rebuilt with auction files cut at M-1 and prices cut at the 5th matched exactly in six auctions, both strategies (one case had no orders on either side).

## Fill and price
A bid is filled at the clearing price if that is inside the limit. In historical bid files for five months, every one of about 23,000 buys more than $0.02 above the node price difference cleared and every one of about 77,000 more than $0.02 below was denied. So node prices are what a small new bid pays.

## Costs
- Tariff Section IV.A Schedule 2: $3.87 per bid, $6.18 more per cleared bid (current rates applied to all years).
- Own price impact, my assumption, inside `gross`: $1/MW + 10% of the price on every fill. A price more than 200% + $25 below the last one is lifted to that level, because such prices belong to a sliver of capacity.
- FTRs carry no NCPC. They were fully funded in 2020-24. A 5% funding shortfall would cost the book about $2,000 a month.
- Not modelled: collateral.

## Search results (October 2020 to December 2024, desk.score)
| | net | t | t 2023-24 | t 2024 | 2020 (3 mo) | 2021 | 2022 | 2023 | 2024 | worst month | double cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| book | $1.22m | 5.97 | 3.60 | 3.66 | 100k | 385k | 291k | 167k | 277k | -$11k | $1.00m |
| forward | $0.63m | 4.62 | 3.51 | 3.03 | 39k | 158k | 184k | 122k | 133k | -$0.6k | $0.53m |

Stress on the slippage assumption:
| | book t (2023-24) | forward t (2023-24) |
|---|---|---|
| three times the slippage | 3.68 (2.23) | 3.63 (3.38) |
| never gain from a price below the last one | 3.39 (1.60) | 2.81 (2.34) |

For the prompt rules at up to 10 MW I also charged the full gap to the next bid on the same path. That cut 2023-24 to about zero (t between -0.35 and 0.44). It overstates impact where the path is not constrained, but it says the prompt half cannot be scaled.

## Versions compared
179 named versions are in `trials.csv`; one version often has two rows. 2024 is not a clean holdout: I saw 2024 totals and firm rankings before fixing the rules, and kept the forward rule after seeing its 2024 result. The slippage and price-floor settings were also changed once after a first run (a tighter floor gave the prompt rules t 3.87 instead of 4.36); I judged the tighter floor too harsh, but I had seen both numbers.

Tried and dropped:
- Copying specialists' later-month awards: t 2.8, 1.9 in 2023-24.
- Virtual supply at Maine wind nodes against the hub: $0.9-2.3/MWh before about $1.1 of charges, nothing left in 2024.
- Outright virtual supply: t 2-3.6, but one directional bet on day-ahead over real-time, and day-ahead ancillary services changed that price in March 2025.

## Size and capacity
About 1,700 MW held on average, 546 bids a month (book); 380 MW, 286 bids (forward). The monitor puts all later-month purchases at about 2,600 MW in 2024, so forward is about 15% of that market. This earns roughly $290k a year for the book. It does not scale to a large fund.

## What would break it
- Another firm running the same screen: 2023 was already the weakest full year.
- The transmission line from Quebec into Maine and any upgrade that moves the constraints: a 12-month history then points at the wrong paths.
- Monthly funding below 100%.
- Few large months: 24 locked months leave little room if one sours.

## My estimate
Chance of passing all marks: book about 45%, forward about 40%. A t between 2 and 3.2 is the most likely miss.

## Running it
`fetch("2019-06-01", end, data_dir)` first: the rules need auctions from October 2019 and prices from June 2019. Then `run(data_dir, "2025-01-01", end)`. Months without complete day-ahead data are left out. About 20 minutes to download 5.5 years, one minute to run.
