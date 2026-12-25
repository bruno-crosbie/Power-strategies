# GB desk: day-ahead auction against cash-out

Search period 21 September 2021 to 31 December 2025. Two strategies are handed in. Frozen 25 December 2026.
All figures are in pounds for a maximum position of 1 MW, after costs. In the scorer, "$" means pounds here.

## The trades
**1. `auction_cashout`.** Two limit orders for each hour of tomorrow in the N2EX day-ahead auction: buy below one price, sell above
another. Whatever fills is left open and settled at the Elexon system price. Both prices are real: an auction price that a price taker
gets, and the price every imbalance is settled at. No intraday fill is assumed.

**2. `auction_cashout_plus`.** The same orders, plus one revision fixed 8.5 hours before each hour. If the expected gap between the
system price and the within-day price is above £5/MWh, buy or sell 2 MW (scaled down when prices are high) over the last eight hours of
trading, and settle at the system price. The fill is the market index price (MID) plus £1/MWh.

Neither needs an asset. Any BSC party with an exchange membership can do both.

## Why it should pay
- Suppliers and generators must fix tomorrow's position in the auction and avoid cash-out. They pay for certainty, in whichever
  direction their side is short. When the auction clears far from what the demand, wind and solar forecasts and recent prices imply, the
  system price on average gives part of that gap back.
- The profit is not a standing risk premium. Selling every hour at auction and settling at the system price made nothing (t = -0.4 in 2023
  to 2025). A plain band around last week's price made most of its money in 2022. The forecasts are what make it work.
- It earns on both sides (£3.1/MWh bought, £3.2/MWh sold) and in every four-hour block of the day (£2.0 to £4.4/MWh).
- The other side is the hedger who cannot carry cash-out risk. The risk taken is real: only 50% of hours win.

## Rule
Orders for day D, fixed at 09:15 UK time on D-1:
1. Inputs: latest NESO wind, demand and embedded solar and wind forecasts; the last eight hours of auction, MID and system prices and
   imbalance volume to 08:00; full days up to D-2; yesterday's auction prices; calendar.
2. Target: system price minus auction price, and the same with the average of system price and MID, over the 7-day price level.
   Two ridge regressions and a small boosted tree model averaged, refitted on the first of each month on up to 1,500 days.
3. The model is evaluated on a grid of possible clearing prices. Buy up to the highest price where the expected gain is over £2/MWh at that
   price and every lower one. Sell from the lowest price where it is over £2 at that price and every higher one. The result is
   two ordinary limit orders per hour. The clearing price is never used to choose size or side.
4. Size: 1 MW, cut in proportion when that hour's price yesterday, or its 7-day mean, is above the 7-day price level.
5. No sales into a day whose forecast peak demand net of wind is in the top 3% of the past year.

Revision (strategy 2): ridge regression on system price minus MID, trained on 730 days. Main inputs are NESO's indicated imbalance, solar,
wind and demand forecasts, and outcomes up to 10 hours before delivery.

## Deadlines and publication times
| Item | Time | Source |
|---|---|---|
| N2EX auction closes | 09:50 UK, D-1 | [Nord Pool GB product specifications](https://www.nordpoolgroup.com/497dea/globalassets/download-center/rules-and-regulations/product-specifications-gb-18.04.23.pdf) |
| Forecasts | publish time stored with each Elexon record; NESO solar run time plus 30 minutes | Elexon WINDFOR, NDF, IMBALNGC; NESO embedded forecast archive |
| Imbalance price and volume | used from 75 minutes after the hour ends | Elexon system prices |
| MID window | trades in the last 8 hours before the notification deadline; half-hour, 1, 2 and 4 hour contracts, equal weight | [Elexon review of the index definition](https://elexon.co.uk/article/market-index-definition-statement-review-2023) |
| Half-hour contracts stop trading | 15 minutes before delivery | Nord Pool specifications above |

The auction file has no time zone label. It is in UTC: it has 24 rows on every clock-change day, and its hourly shape matches MID best at zero
shift in both winter and summer.

## Costs
- Auction leg into cash-out: £0.50/MWh. Nord Pool's Nordic and Baltic schedule charges EUR 0.055/MWh for trading and clearing
  ([2026 schedule](https://www.nordpoolgroup.com/4a7ad8/globalassets/trading-and-services/nord-pool-fee-schedule-2026-nordic-and-baltic-market.pdf)).
  I found no public GB schedule and could not read Elexon's notified volume charge. The rest of the £0.50 is for these and own price impact.
- Within-day leg: £1.00/MWh.
- BSUoS: not paid. Since April 2023 only final demand pays it ([NESO](https://neso.energy/charging/balancing-services-use-system-bsuos-charges)).
- Not included: credit cover at Elexon and the exchange, and fixed membership fees.

## Search-period results (`desk.score`, walk-forward)
| | mwh | net £ | net £/MWh | t | Net at double cost | Net without best 5 days | Worst day |
|---|---|---|---|---|---|---|---|
| **1. `auction_cashout`**: Sep to Dec 2022 | 2,005 | 11,418 | 5.69 | 1.2 | 10,415 | 1,530 | -2,087 |
| 2023 | 4,479 | 14,310 | 3.20 | 2.5 | 12,071 | 9,059 | -1,285 |
| 2024 | 2,990 | 9,167 | 3.07 | 3.0 | 7,672 | 5,976 | -637 |
| 2025 | 3,190 | 10,262 | 3.22 | 3.5 | 8,667 | 7,389 | -664 |
| All | 12,664 | 45,157 | 3.57 | 3.7 | 38,825 | 35,269 | -2,087 |
| **2. `auction_cashout_plus`**: Sep to Dec 2022 | 5,408 | 31,532 | 5.83 | 2.6 | 27,127 | 16,572 | -3,239 |
| 2023 | 8,443 | 34,598 | 4.10 | 4.1 | 28,394 | 26,224 | -1,176 |
| 2024 | 4,035 | 12,768 | 3.16 | 3.6 | 10,228 | 8,963 | -532 |
| 2025 | 4,299 | 12,174 | 2.83 | 3.2 | 9,470 | 8,892 | -705 |
| All | 22,185 | 91,071 | 4.10 | 5.4 | 75,218 | 76,111 | -3,239 |

These are too good as a forecast. The model form was chosen while looking at all of these years, 2025 included, so 2025 is not a
clean confirmation. The second half of 2025 made only a quarter of that year's profit in both strategies.

## Attempts to kill it
- **One day decides the tight-day rule.** Without rule 5, 8 January 2025 lost about £10,000 per MW, and the ridge-only version
  fell from t = 4.9 to 2.9 for 2023 to 2025. The rule has a reason (scarcity pricing hits only the seller), but I wrote it after seeing that day.
- **Sizing on the clearing price.** An earlier version cut size by the price that cleared. That cannot be sent as an order, so it was replaced.
- **Block contracts blur MID.** It mixes 4-hour block trades into single half-hours, so any rule that trades the shape inside a block against MID
  shows false profit. Strategy 1 does not use MID as a fill. In the revision, hour-of-day inputs are 4-hour blocks only. With those
  inputs the £3 version's t for 2025 went from about 2.3 to -0.2. At £5 its own t is 4.1, 2.8 and 1.1 in 2023, 2024 and 2025.
- **Leaving at MID instead of cash-out**, at £1.50/MWh: still £1.0/MWh for strategy 1, t = 2.2 in 2023 to 2025.
- **Placebo.** The same orders moved one or two weeks: t = 0.8 and -1.0.
- **Leak test.** Orders for 4 dates, one of them a clock change, and 12 revisions were rebuilt with later data removed. All were identical.
- **Winsorised.** Daily profit clipped at the 1st and 99th percentile: t = 5.0 for 2023 to 2025 (strategy 1).

## The idea that did not survive: trading just before the deadline
On paper, buying or selling at MID 30 minutes before delivery and settling at the system price looks superb (t of 8 to 13 in every full year,
at £1/MWh). I do not believe it. New information arriving between 8 hours and 30 minutes before delivery already moves MID, an
eight-hour average, by £0.66 to £0.84 for each £1 it moves the expected system price. So the price on the screen in the last minutes must
have moved by at least that much, and MID is not the price the trade would get. Free data cannot settle this. Actual trades or order
book data for the last hour would.

## Size and what would break it
- **Capacity is small.** Near balance the system price moves about £0.11/MWh for each extra MWh of net imbalance. After own impact, strategy 1 makes
  about £91,000 a year at 10 MW, £111,000 at 20 MW, and loses money at 40 MW. The £0.50 cost covers own impact up to about 8 MW.
- **Tail.** A seller is exposed to a system price that can reach £6,000/MWh.
- **Regulation.** Traders may hold imbalance positions today, but government proposals could restrict it
  ([arXiv 2610.28075](https://arxiv.org/pdf/2610.28075)). A compliance check is needed before trading.
- **Crowding.** More batteries and traders doing the same narrows the gap.
- **Prices.** System prices are the latest settlement run, not the first published figure.

## Versions compared
`trials.csv` lists 336 scored versions (plus the two frozen rows), kept or not, including early ones on slightly different inputs. Many differ only in threshold, size
or exit. Net per MWh is blank where only gross was printed; the t-statistic is always after costs. About 20 diagnostics (season splits, placebos, size) are not listed.

## My estimate
Chance of passing on 2026: about 15% for strategy 1 and 20% for strategy 2. The mark of t = 3.2 on one year needs a Sharpe ratio above 3, which is
about what the search years showed before any allowance for selection. More likely is a profit with t between 1 and 2.5. The two share the
same auction orders, so they are not independent tests.

## For the lead
- `fetch` adds its own date lock, because `desk.get` does not see dates inside URL-encoded NESO queries. No request of mine asked for locked data
  except one: an unfiltered three-row probe of the N2EX table returned hourly prices for 22 and 23 September 2026. They were not used.
- Search-period files are in `/home/user/desk/gb/final`. Fetch 1 January 2026 on into the same folder, then `run(folder, "2026-01-01", end)`.
  The history is needed. `run` takes about 4 seconds per month scored. It needs lightgbm.
- An hour with a missing input or price is not traded.
