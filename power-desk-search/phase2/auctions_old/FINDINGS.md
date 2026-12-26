# Transmission rights auctions: New England and California

A transmission right pays the difference in day-ahead congestion price between two places, every hour of a month. It is bought in a monthly auction. All money is in US dollars. "Net" is after published fees. t-statistics are on monthly profit (Newey-West, 1 lag).

## Summary
1. **New England fails its older-year test.** 79 months from March 2014 to September 2020: net $204k, t 0.38, against a mark of 2.5. One month, August 2015, lost $467k.
2. That loss is real, not a data fault. The frozen rule's own limits allowed it.
3. Counting every year (March 2014 to November 2026, 153 months) New England made $2.49m, t 3.35, Sharpe ratio 1.03. From 2017 it was profitable in every year: t 5.8, Sharpe ratio 2.1.
4. **It probably still pays, but the evidence is thin.** 2025 made $763k, of which $325k came in December. 2026 made $66k in eleven months. In 2025-26 the orders for the coming month earned $129k (t 1.22); orders for later months earned $700k (t 2.21).
5. **California has no older-year test**: public data start in December 2021. Its $882k in 2025-26 (t 2.92) is $136k in 2025 and $746k in 2026.
6. California's 2026 gain was shared by all trading firms ($3m in 2025, $35m in 2026). It is a good year for the trade, not proof of this rule.
7. **California's score left out its own price impact.** Public bids for 2022-24 put it at $0.10 to $0.23/MWh, against a net profit of $0.29/MWh. With that charge, 2025-26 falls to between $186k (t 0.6) and $579k (t 1.9).
8. Neither can be scaled. Both need a forward record: see `forward.md`.

---

# Part 1. New England

## Why it pays and who loses
- The ISO sells what is left of the network. There is no reserve price. The auction money and the congestion payout both belong to load, so load loses when rights are sold cheaply.
- Every monthly award from February 2013 to November 2026 was priced and settled (New York interface left out). Holders as a group made $88m over what they paid. They won in 12 of 14 years; 2019 lost $2.8m and 2023 lost $0.1m. The t-statistic is 4.85.

| Class of holder | Firms | Cost $m | Payout $m | Net $m | Net $/MW-month | t |
|---|---|---|---|---|---|---|
| Trading firms | 32 | 56.7 | 120.2 | +63.5 | 19.9 | 5.56 |
| Generation owners | 28 | 52.4 | 76.9 | +24.4 | 13.0 | 2.65 |
| Retail suppliers and utilities | 18 | 5.2 | 4.7 | -0.5 | -2.9 | -0.18 |
| Not classified | 26 | 0.6 | 0.7 | 0.0 | 0.6 | 0.01 |

- Classes were assigned by hand from company names. That is a judgement, not a published list.
- Two specialists won in every year they took part: MAG Energy Solutions (13 of 13, $10.5m) and Transgrid Midwest (12 of 12, $14.6m).
- Losing holders were mostly hedgers and some traders: Dynegy -$3.5m (5 winning years of 14), Citigroup -$1.4m (1 of 10), BP Energy -$1.4m, SociVolta -$1.2m, PSEG -$1.0m.
- So the profit is mainly a discount given by load. Only a small part comes from outguessing other bidders.
- Limit: this covers monthly auctions only, at clearing price, without fees. A hedger's loss here may be offset by its power position.
- Files: `ne_who_by_class.csv`, `ne_who_by_class_year.csv`, `ne_who_by_firm.csv`.

## Older-year test
Plan fixed first in `PLAN.md`. Scored once.

| Period | Months | Net | t | Note |
|---|---|---|---|---|
| **March 2014 to September 2020 (the test)** | 79 | **+$204k** | **0.38** | fails |
| of which 2014-2016, monthly payout data | 34 | -$423k | -0.89 | declared split |
| of which January 2017 on, unchanged data | 45 | +$627k | 3.71 | declared split |
| Later-month orders alone, from December 2019 | 10 | +$167k | 2.17 | too short |

Other marks for the headline test: at double costs $10k; without the best month $121k; first half -$369k, second half +$573k; worst month -$467k.

The 2017-2020 result is good but was not the headline. It must not be quoted as a pass.

### Checks for faults
- **Duplicates.** No order appears twice under one rule. 1,149 orders repeat a path because both prompt rules chose it. Those paths can reach 20 MW, not 10 MW. This is how the frozen rule works in all years.
- 19% of older award rows are identical to another row. The share is the same after 2019 (20 to 32%), so these are separate awards and not a loading fault. Orders use each path once.
- **Prices.** Award prices equal the difference in node prices for all 620,834 awards that could be compared. No node has two prices in one auction.
- **Funding.** The monitor states that 3.6% of positive payouts went unpaid in 2014 and that rights were fully funded in 2015 ([2015 report](https://www.iso-ne.com/static-assets/documents/2016/05/2015_imm_amr_final_5_25_2016.pdf), section 4.2). Reports for 2016 to 2020 say the same for later years. The 2014 cut was applied.
- **Fast copy.** The code used for attribution gives the same 22,433 orders and the same net to the cent.
- **Leak test.** Orders for eight months between 2014 and 2020 were rebuilt with all later files removed. All eight were identical.
- **Fault found in the first phase.** Price files for 2019-20 list some nodes twice, and the first loader added both. The corrected search result is $1.233m, t 6.13 (first run $1.221m, t 5.97). 2025-26 is $828k, t 2.35 (first run $812k, t 2.30).

### August 2015
- **The payout is real.** On-peak congestion averaged $94.8/MWh for the whole month at all 14 nodes of the New Hampshire seacoast pocket (Schiller, Portsmouth, Ocean Road, Great Bay, Chester, Kingston). Off-peak it was $1.54/MWh. A file error would not hit one electrical pocket in one class of hours.
- Other holders were caught the same way. J. Aron lost about $0.9m and Public Service Company of New Hampshire about $1.2m on rights out of this pocket. NextEra, Saracen and Macquarie collected $5.7m.
- **The position is real.** The rule copied a July award from Kingston to Garvins. It bought 10 MW at -$36.6/MW, so it was paid $366 to take on the obligation. It then owed $32,222/MW. The loss was $322k.
- Two more orders out of the same pocket (Chester, 4.9 MW) lost $157k. They came from the history rule.
- **The frozen limits allowed it.** The size rule uses the past year's swing in payout. That path had paid almost nothing for a year, so the rule gave it the full 10 MW. The one-bet-per-group filter also missed the link between the orders.
- **Collateral would not have stopped it.** The present policy formula would have asked for about $350 on that position.
- Warning signs existed but the rule does not read them. The path had cost holders $67/MW in June and $482/MW in July. The July figure was not final at the order deadline. The clearing price fell from -$10 to -$37.

## Does it still pay, counting every year?
| Year | Net $k | $/MWh | Sharpe ratio | Later months $k | History $k | Copy $k |
|---|---|---|---|---|---|---|
| 2014 (10 months) | -78 | -0.009 | -1.8 | | 48 | -126 |
| 2015 | -457 | -0.072 | -1.0 | | -120 | -338 |
| 2016 | 112 | 0.028 | 1.4 | | 54 | 58 |
| 2017 | 141 | 0.031 | 3.3 | | 67 | 73 |
| 2018 | 159 | 0.019 | 1.5 | | 38 | 121 |
| 2019 | 37 | 0.007 | 1.2 | 6 | 26 | 5 |
| 2020 | 627 | 0.099 | 3.9 | 421 | 128 | 77 |
| 2021 | 390 | 0.051 | 3.4 | 167 | 158 | 65 |
| 2022 | 270 | 0.042 | 3.7 | 184 | 50 | 36 |
| 2023 | 193 | 0.033 | 2.4 | 122 | 52 | 19 |
| 2024 | 271 | 0.047 | 3.0 | 133 | 47 | 91 |
| 2025 | 763 | 0.111 | 2.5 | 618 | 33 | 112 |
| 2026 (11 months) | 66 | 0.009 | 1.0 | 82 | -1 | -15 |

- This is one continuous run. It differs from the first-phase score because later-month orders for late 2020 were also placed in the auctions of early 2020.
- **All years:** $2.49m, t 3.35, Sharpe ratio 1.03. Without August 2015: $2.96m, t 5.47. That month cannot be left out of a fair count.
- **No steady decay.** The trend since 2017 is +$2k a month per year, with an error of $1k (simple regression).
- **Recent evidence is weaker.** For 2025-26, t is 2.33. Without the best three months, net falls from $829k to $331k.
- **The coming-month half has faded.** It earned $593k in 2020-24 and $129k in 2025-26. It lost $16k in 2026.
- **Plain statement:** the later-month orders have made money in each of seven years, and holders as a group still pay less than they collect. That supports a real effect. The latest year is close to zero, and the headline older-year test failed. The effect is "not settled", not proven.

## Where the profit comes from
**By auction timing.** 70% of the profit comes from 13% of the MWh.

| Months ahead | Net $k | $/MWh | t |
|---|---|---|---|
| Coming month | 759 | 0.010 | 1.39 |
| 1 to 3 | 726 | 0.133 to 0.148 | 4.0 to 4.3 |
| 4 to 7 | 648 | 0.111 to 0.220 | 3.2 to 3.8 |
| 8 or more | 360 | 0.286 | 2.40 |

**By season.** Autumn +$1,313k (t 3.92), winter +$755k (2.03), spring +$547k (3.12), summer -$122k (-0.25; positive without August 2015). Autumn months have the most later-month orders behind them.

**By hours.** On-peak +$1,496k ($0.037/MWh, t 2.49). Off-peak +$996k ($0.022/MWh, t 4.02).

**By place.** Generator to load node +$1,208k (t 5.45), load node to load node +$718k (2.68), generator to generator +$441k (3.86). Load node to generator lost $186k, which is the August 2015 position.

**By price paid.** Every price band made money. Paths that pay the holder to take them made $830k with t of only 1.51, because all the large losses are there. Low but positive prices ($1 to $25) made $742k with t 4.06.

**Concentration.** In 2025-26 the ten best paths made $307k of $829k. Many lead to Berlin, New Hampshire, and to Livermore, Maine. December 2025 was broad: 741 fills, 57% of them winning, and the ten best gave $56k of $327k. The profit came from orders placed in every auction of the year.

## What each input is worth
One change at a time. All years are seen data, so no row here is a new pass.

| Change | Net all years $k | t | Older t | Search t | 2025-26 t | t from 2017 | Worst month $k | Net $/MWh |
|---|---|---|---|---|---|---|---|---|
| **frozen rules** | 2,493 | 3.35 | 0.38 | 5.23 | 2.33 | 5.8 | -467 | 0.029 |
| no copy of best firms (shadow) | 2,315 | 4.39 | 1.7 | 4.82 | 2.06 | 4.87 | -147 | 0.094 |
| no history rule | 1,911 | 3.22 | -0.03 | 4.68 | 2.51 | 5.23 | -320 | 0.027 |
| no later-month orders | 759 | 1.39 | 0.07 | 4.65 | 1.22 | 5.63 | -467 | 0.010 |
| only later-month orders | 1,733 | 3.95 | 1.67 | 4.02 | 2.21 | 4.07 | -1 | 0.161 |
| copy every firm, not the best four | 1,904 | 1.75 | -0.2 | 4.71 | 2.19 | 5.47 | -906 | 0.012 |
| no one-bet-per-group filter | 23,366 | 3.22 | 2.02 | 3.32 | 0.96 | 3.51 | -1,167 | 0.038 |
| no price limit | 409 | 0.36 | -0.56 | 1.18 | 0.2 | 1.12 | -452 | 0.004 |
| no counter-flow (last price below 0 skipped) | 1,267 | 3.09 | 0.02 | 3.78 | 2.28 | 4.35 | -148 | 0.023 |
| no minimum past payout ($10/MW) | 3,534 | 4.16 | 1.11 | 5.25 | 2.51 | 6.32 | -466 | 0.026 |
| no cap on share of negative months | 2,563 | 3.38 | 0.46 | 5.32 | 2.24 | 5.68 | -466 | 0.029 |
| six months of payouts, not twelve | 2,108 | 2.36 | 0.16 | 4.55 | 1.18 | 4.38 | -602 | 0.024 |
| awards one month older | 2,614 | 3.61 | 0.75 | 5.08 | 1.96 | 5.48 | -387 | 0.030 |
| limit 100% of past payout | 2,666 | 3.39 | 0.35 | 5.09 | 2.29 | 5.59 | -468 | 0.031 |
| limit 50% of past payout | 2,184 | 3.14 | 0.22 | 5.49 | 2.5 | 6.13 | -466 | 0.027 |
| half position cap (5 MW) | 1,845 | 3.46 | 0.49 | 5.01 | 2.16 | 5.33 | -309 | 0.036 |
| equal MW, not risk-sized | 8,257 | 4.01 | 1.37 | 3.53 | 2.47 | 4.35 | -468 | 0.118 |
| no own impact charged | 2,987 | 3.98 | 0.78 | 5.73 | 2.59 | 6.48 | -465 | 0.035 |
| triple own impact | 1,504 | 2.06 | -0.42 | 4.14 | 1.8 | 4.36 | -470 | 0.018 |
| no floor on low prices | 3,572 | 4.07 | 0.59 | 5.21 | 2.78 | 6.03 | -466 | 0.042 |
| never gain from a lower price | 1,025 | 1.47 | -0.53 | 3.42 | 1.44 | 3.65 | -469 | 0.012 |

- **The price limit matters most.** Without it, net falls by 84% and no period has a t above 1.2.
- **Later-month orders carry the result.** Without them, t falls to 1.39.
- **Copying the best firms adds little money and most of the bad risk.** Without it, net falls by $178k but t rises to 4.39 and the worst month shrinks from -$467k to -$147k. This was seen after the fact and cannot be adopted without a new test.
- **The one-bet-per-group filter controls size.** Without it the book is several times larger, and the assumed prices no longer hold.
- **Cheap fills matter.** If a bid could never gain from a price below the last one, t falls to 1.47 (all years) and 1.44 (2025-26). Part of the profit relies on real fills at prices that have dropped. The floor in the frozen rule removes only the extreme ones.
- **Two filters add nothing.** The $10/MW minimum payout and the cap on negative months could be dropped.
- **Delay.** Using awards one month older changes net from $2.49m to $2.61m. The edge does not depend on fast reading of the latest awards. It is a slow discount, not short-lived news.

## Costs and price impact
- Fees are $3.87 a bid and $6.18 a cleared bid. They total $545k over all years, 18% of gross.
- The score already includes an assumed own impact of $1/MW plus 10% of price.
- **Check against real bids, 2020-24.** Our MW were made to push out the cheapest competing bids. At frozen size the book makes $1.33m to $1.44m (t 5.0 to 5.2), against $1.75m under the frozen assumption. Later-month orders are almost unchanged ($0.97m to $1.01m). Coming-month orders fall by about half, to $0.36m to $0.43m.
- **Weak point of this check.** 91 to 97% of later-month fills had no competing bid for the same capacity. For those the assumed impact was used. Their true impact is not known.

## Size
| Size | Net 2020-24, $m | t |
|---|---|---|
| 0.25 x | 0.19 to 0.22 | 3.0 to 3.4 |
| 1 x (about 1,300 MW held) | 1.33 to 1.44 | 5.0 to 5.2 |
| 2 x | 2.71 to 2.87 | 5.2 to 5.3 |
| 3 x | 3.69 to 3.92 | 4.8 to 4.9 |
| 5 x | 5.07 to 5.09 | 4.1 to 4.2 |
| 10 x | 2.7 to 4.4 | 1.3 to 2.3 |

- These figures probably flatter large sizes, for the reason above. At 1 x the later-month orders are already about 15% of that market. Two times is a cautious ceiling.
- **Collateral.** The policy asks for a multiple of the 36-month standard deviation of the path's congestion, times MW and hours ([Financial Assurance Policy](https://www.iso-ne.com/static-assets/documents/regulatory/tariff/sect_1/sect_i.pdf), section VI). The multipliers used are 1.645, and 1.2 times more for counter-flow ([ISO memo, 2017](https://www.iso-ne.com/static-assets/documents/2017/10/2d2_9_11_2017_1a3_ftr_fa_methodology_redline_memo.pdf)). Today's posted values were not checked.

| | Average collateral | Peak | Net a year | Return on average | Return on peak |
|---|---|---|---|---|---|
| Book 2021-24 | $0.91m | $2.04m | $281k | 31% | 14% |
| Book 2025-26 | $0.79m | $1.18m | $433k | 55% | 37% |
| Later months only 2021-24 | $0.55m | $1.36m | $151k | 27% | 11% |
| Later months only 2025-26 | $0.45m | $0.76m | $365k | 80% | 48% |

- Collateral is not enough capital. A repeat of August 2015 needs another $0.5m in reserve.
- A firm that trades only these rights gets no credit limit (policy, section II.F). It must post cash or a letter of credit.

## Bad days
- Worst months: August 2015 -$467k, February 2026 -$33k, December 2014 -$28k, September 2018 -$20k, July 2018 -$20k.
- Since 2017 the largest fall from a peak is $61k, in January to March 2026.
- The large losses share one cause. The book holds an obligation out of an area that later becomes import-limited. The holder is paid a few dollars and can owe thousands.
- 2017-26 has no such event in this book. It has had several near it: single positions lost $16k in 2017 and $14k in 2026.
- A 5% cut in funding would cost about $2k a month.

## What would stop it
Fixed now, for the forward record:
- Stop if the loss from the highest point reaches **$90k** (1.5 times the worst since 2017).
- Stop if net profit over any 12 settled months is below zero.
- Stop if one position loses more than **$50k**. That would mean the size rule has failed again.
- Later-month orders alone: stop at a loss of **$60k** from the highest point, about three months of their average profit.
- Review if positive payouts are funded below 95% in any month.

## Open questions
- Impact on later-month paths that nobody else bids for.
- Whether customer names are in the monthly file on the day of posting. This was assumed.
- Today's collateral multipliers.
- Older fee rates. Today's were used for all years.

## Next test
Later-month orders alone, on paper, from the February 2027 auction. A version without the copy rule and with a cap on counter-flow size is worth freezing beside it as a new strategy.

---

# Part 2. California

All months here are seen. September 2022 to December 2024 was the search period; 2025-26 was scored once by the lead. Nothing below is a new pass. The rebuild matches the saved results within two cents in all 47 months that were saved.

## Why it pays and who loses
- The auction sells rights that load must back. The market monitor puts the loss to ratepayers at $66m in 2024 ([2024 annual report](https://www.caiso.com/documents/2024-annual-report-on-market-issues-and-performance-aug-07-2025.pdf), section 5).
- Every monthly award was settled with the same payout cut as the rule. Holders without load made $92.7m over 51 months (t 2.6). Load-serving holders lost $6.7m in the same auctions (t -2.2).
- 47% of trading holders made money. The best five took 69% of the group's net profit.

| Trading holders, monthly auctions | Payout $m | Cut $m | Paid $m | Net $m | $/MW-month |
|---|---|---|---|---|---|
| 2022 (4 months) | 96.5 | 33.0 | 42.9 | 20.6 | 165 |
| 2023 | 217.8 | 62.9 | 130.0 | 24.9 | 69 |
| 2024 | 212.2 | 78.4 | 124.9 | 8.8 | 25 |
| 2025 | 215.0 | 72.9 | 138.9 | 3.2 | 9 |
| 2026 (11 months) | 203.7 | 54.8 | 113.8 | 35.1 | 106 |

- The rule's monthly profit has a correlation of 0.48 with this total.

## Older-year test
It cannot be done. Named awards, public bids and node prices are not on the public site before December 2021. Two unseen months could be scored: July 2022 -$27k and August 2022 +$14k. They prove nothing.

## Where the profit comes from
| | 2022-24 $k | 2025 $k | 2026 $k | All $k | t |
|---|---|---|---|---|---|
| Net | 1,612 | 136 | 746 | 2,494 | 4.36 |
| On-peak | 1,392 | 95 | 529 | 2,016 | 4.14 |
| Off-peak | 220 | 42 | 217 | 478 | 2.35 |
| Winter | 546 | 16 | -7 | 555 | 1.7 |
| Spring | 571 | 12 | 226 | 809 | 2.4 |
| Summer | 44 | 157 | 272 | 473 | 1.6 |
| Autumn | 451 | -49 | 255 | 657 | 1.8 |

- On-peak earns $0.42/MWh and off-peak $0.13/MWh.
- No season is reliable alone. March is the best month of the year ($512k); December and August are the weakest.

**By area of the main constraint** (each path is assigned to the constraint that moved it most; area is read from bus numbers):

| Area | Net $k | t | 2025 $k | 2026 $k |
|---|---|---|---|---|
| PG&E | 1,324 | 3.6 | -16 | 359 |
| Named limits, outage limits and interties | 691 | 2.9 | 49 | 254 |
| SCE | 241 | 1.8 | -16 | 59 |
| Other | 139 | 1.6 | 75 | 29 |
| SDG&E | 99 | 1.3 | 45 | 45 |

- **The constraints change every year.** The five best give 35% of all profit and the ten best 51%. Panoche-Gates made $281k in 2022-24, then lost $35k in 2025.
- In 2026 the best was Northern-Scott 115 kV at $117k. It had lost $20k in 2022-24.
- Limits named after a single outage made $173k of 2026's profit, against $1k in 2025.
- **By price.** Paths that pay the holder made $1,082k (t 5.6). Paths at $50 to $500 made $938k (t 4.0). Paths above $500 made $9k on $4.3m paid.

**By path.** Half of all awards make money (50.1%). The best 1% made $2.30m and the worst 1% lost $1.28m. In 2026 the ten best paths made $137k of $746k, so no single path decides it.

**By copied firm** (public owner codes). 96 firms were copied. The top three gave 32% of net.

| Owner code | Net $k | 2025 $k | 2026 $k | t |
|---|---|---|---|---|
| EMM1 | 332 | 23 | 112 | 4 |
| CACR | 252 | -2 | 86 | 3 |
| TRIO | 218 | -9 | 62 | 2 |
| SPTL | 198 | 12 | 9 | 3 |
| METW | 193 | 2 | 100 | 3 |
| MAG1 | 168 | 19 | 12 | 3 |
| CALJ (worst) | -58 | 6 | 0 | -1 |

t-values in this table are rounded. The best firms were picked after the fact. The first phase found that choosing firms by past results did not work (t 1.0 to 1.7).

## Dependence on the payout cut
When a constraint is oversold, holders are paid less. The cut is modelled from the ISO's monthly report. It takes 27% of the rule's positive constraint value.

| Cut used | Net all $k | t | 2025 $k | 2026 $k | t 2025-26 |
|---|---|---|---|---|---|
| Model x 1.00 | 2,822 | 4.78 | 187 | 790 | 3.21 |
| **Model x 1.10 (frozen)** | **2,494** | **4.36** | **136** | **746** | **2.92** |
| Model x 1.25 | 2,102 | 3.86 | 63 | 680 | 2.48 |
| Model x 1.40 | 1,715 | 3.29 | -10 | 615 | 2.03 |
| Model x 2.00 | 273 | 0.61 | -239 | 371 | 0.44 |
| Published market-wide share each month | 2,014 | 3.67 | 100 | 636 | 2.71 |
| Flat 40% | 831 | 1.85 | -30 | 334 | 1.47 |

- The profit is gone at a flat cut of about 46%. The published share was above that in only one month: July 2024, 72%.
- **A point to watch.** From May to September 2026 the model gives the rule a cut of 8 to 20%. The whole market was cut 18 to 34%. The rule may hold less of the oversold constraints, or the model may be too kind. Using the market-wide share lowers 2026 by $110k.

**October and November 2026** have no report yet, so 31% was used.

| Cut in those two months | 2026 $k | t 2025-26 |
|---|---|---|
| 0% | 945 | 2.75 |
| 20% | 816 | 2.91 |
| 31% (used) | 746 | 2.92 |
| 40% | 688 | 2.86 |
| 60% | 559 | 2.43 |
| 80% | 431 | 1.76 |

No likely value of the missing reports changes the reading.

## What each input is worth
| Change | Net $k | t | t 2022-24 | 2025 $k | 2026 $k | t 2025-26 | Worst month $k | $/MWh |
|---|---|---|---|---|---|---|---|---|
| **frozen rule** | 2,494 | 4.36 | 3.41 | 136 | 746 | 2.92 | -66 | 0.291 |
| first half only (paths that paid) | 1,197 | 3.55 | 2.25 | 159 | 612 | 2.97 | -44 | 0.232 |
| second half only (mean-variance mix) | 3,712 | 3.97 | 3.41 | 94 | 881 | 2.51 | -126 | 0.301 |
| no past-profit filter: copy every trader award | 1,333 | 2.96 | 2.07 | 34 | 748 | 2.21 | -54 | 0.180 |
| copy load-serving holders instead | 339 | 1.05 | -0.37 | 57 | 368 | 2.07 | -145 | 0.192 |
| copy every holder | 2,452 | 4.34 | 3.36 | 136 | 750 | 2.92 | -73 | 0.290 |
| no payout cut assumed in choosing | 2,364 | 3.65 | 2.93 | 112 | 677 | 2.3 | -97 | 0.252 |
| six past months, not twelve | 2,736 | 3.61 | 2.48 | 210 | 1,006 | 2.75 | -145 | 0.273 |
| limit at last price | 1,939 | 3.95 | 3.01 | 100 | 567 | 2.89 | -59 | 0.308 |
| no price limit | 3,733 | 2.61 | 1.81 | 276 | 1,065 | 2.5 | -382 | 0.283 |
| awards one month older | 1,763 | 2.28 | 1.75 | 3 | 545 | 1.72 | -130 | 0.200 |
| awards two months older | 1,455 | 2.17 | 1.55 | -72 | 652 | 1.63 | -154 | 0.164 |

- Before own impact. All rows are seen data.
- **Fresh awards matter.** Awards one month older cut net by 29% and t from 4.36 to 2.28. In 2025 nothing was left. This fits short-lived knowledge of outages, and it is the opposite of New England.
- **Whom to copy matters.** Load-serving holders give t 1.05.
- **The past-profit filter helps a little.** Copying every trader award in proportion gives t 2.96. The same half-book with the filter gives t 3.55. In 2026 the unfiltered copy did better ($748k against $612k).
- **The price limit** cuts the worst month from -$382k to -$66k.
- The frozen book has a higher t than either half alone.

## Costs and price impact
- The frozen score charges $1 a bid and $0.01/MWh. **It charges nothing for its own effect on price.** This is the largest gap in the California result.
- **Can a small bid be filled at the clearing price?** Yes, mostly. On paths where nobody held seasonal rights, bids above the node price difference add up to 375,500 MW. Awards there were 375,800 MW. On paths like ours, 85 to 94% of paths were filled in full.
- Other bids above the price were often not awarded. The public file does not say whether a bid is to buy or to sell. Most of these are probably offers to sell seasonal rights. That is an inference.
- **Own impact, 2022-24.** Our MW were made to push out the cheapest competing awards.

| Charge at frozen size | Impact $/MWh | Net 2022-24 $k (t) | Net 2025-26 $k (t) | All $k (t) |
|---|---|---|---|---|
| None (frozen score) | 0 | 1,612 (3.41) | 882 (2.92) | 2,494 (4.36) |
| Rise beyond the cheapest rival, like paths | 0.10 | 1,061 (2.45) | 579 (1.91) | 1,640 (2.95) |
| Rise beyond the cheapest rival, same path | 0.11 | 996 (2.54) | 543 (1.79) | 1,539 (2.78) |
| Full gap to the next bid, like paths | 0.19 | 544 (1.25) | 295 (0.96) | 839 (1.54) |
| Full gap to the next bid, same path | 0.23 | 346 (0.91) | 186 (0.60) | 531 (0.98) |

- "Like paths" are paths whose two ends cleared within $5 or 2% of ours. The full gap overstates impact, because the price is often set elsewhere on the network. The truth probably lies nearer the first two rows.
- The 2025-26 column carries the 2022-24 impact forward per MWh. Bids for 2025-26 were not downloaded.
- With any of these charges, 2025 made nothing or lost money.

## Size
| Size | Net 2022-24 $k, low to high | t, low to high |
|---|---|---|
| 0.25 x | 130 to 347 | 1.2 to 3.0 |
| 0.5 x | 249 to 624 | 1.2 to 2.8 |
| 1 x | 346 to 1,061 | 0.9 to 2.5 |
| 2 x | -31 to 1,546 | 0.0 to 2.0 |
| 3 x | -851 to 1,603 | -0.8 to 1.4 |
| 5 x | -3,414 to 837 | -2.3 to 0.5 |

Frozen size is already the sensible limit. Above two times it adds risk and little money.

**Collateral.** For a bid: MW times the bid price plus a credit margin. For a holding: the margin less the lower of auction price and past value ([tariff section 12.6](https://www.caiso.com/documents/section-12-credit-worthiness-as-of-jul-26-2024.pdf)). The minimum to bid is $100,000. The margin was worked out from the past 12 monthly payouts, because the units of the ISO's own margin table could not be confirmed.

| Period | Average need | Peak | Net a year | Return on average |
|---|---|---|---|---|
| 2022-24 | $1.89m | $3.34m | $691k | 37% |
| 2025 | $0.89m | $1.19m | $136k | 15% |
| 2026 | $0.81m | $1.29m | $814k | 100% |

Need is high only while bids are open. Holding the awards takes about a quarter of it. Returns are before own impact.

## What changed between 2025 and 2026
Net profit rose by $609k. Splitting the change per MWh:

| Cause | Effect $k |
|---|---|
| Higher payout ($0.91 to $1.05/MWh) | +218 |
| Lower price paid ($0.40 to $0.27/MWh) | +205 |
| Lower payout cut ($0.40 to $0.30/MWh) | +159 |
| More MWh (1,403 to 1,638 GWh) | +23 |

- **It was the market.** Trading firms' net went from $3.2m to $35.1m. The rule only copies them.
- **The new day-ahead market began on 1 May 2026**, together with the extended day-ahead market with PacifiCorp ([CAISO release](https://www.caiso.com/about/news/news-releases/edam-is-live-pacificorp-and-caiso-successfully-launch-new-market-may-1)). May to November made $581k, against $133k in the same months of 2025.
- Some of the gain came earlier. March and April 2026 made $172k, against -$13k a year before.
- Total congestion from May to November was 8% lower than a year earlier. Trading firms' payouts were 34% higher. So the rights they held paid better; congestion did not grow.
- **Cause not known.** Seven months cannot separate the new market from weather, outages and cheaper auctions. A gain that starts with a rule change may fade as prices adjust.

## Bad days
- Worst months: July 2024 -$66k, October 2023 -$62k, September 2024 -$60k, December 2025 -$49k, August 2024 -$45k.
- July 2024 had the largest published cut of all (72%).
- The largest fall from a peak was $171k, before own impact.

## What would stop it
- Stop if the loss from the highest point reaches **$250k** (1.5 times the worst seen).
- Stop if net profit after a $0.10/MWh impact charge is below zero over any 12 settled months.
- Stop if the published market-wide cut is above 45% for three months in a row.
- Stop if owner names are no longer published before the next auction closes.

## Open questions
- Own impact in 2025-26, and on paths with no competing award (18 to 53% of orders).
- Why the rule's cut fell below the market's after May 2026.
- The credit margin the ISO would really ask.
- The proposed change on loop flow (FERC docket ER26-3305) and its effect on what is sold.

## Next test
A paper record from the February 2027 auction, with the $0.10/MWh impact charge fixed in advance.
