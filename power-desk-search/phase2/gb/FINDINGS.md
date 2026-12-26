# GB day-ahead auction held to cash-out: second phase
Rule: `auction_cashout`. Limit orders in the N2EX hourly auction, held to the Elexon system price. £ per 1 MW of maximum position, after £0.50/MWh, unless stated. 25 December 2026.

## Summary
1. **The older-year test passed its mark.** 1 October 2017 to 24 June 2021, one score: £21,303, £2.48/MWh, t 3.76 (mark 2.5). Double cost and the loss of the best 5 days leave it in profit.
2. **The profit faded inside that period.** 2017-19: t 6.3. January 2020 to June 2021: t 0.4. The two unseen periods pooled (older years and 2026): Sharpe ratio 2.07, t 4.1.
3. **If open positions had paid BSUoS, the older result would be a loss** (-£9,046, t -1.57). The charging code put BSUoS on metered volume only, so a trader without meters did not pay it.
4. **The first phase used first published system prices.** On the final settlement run the profit is 5 to 6% lower: £2.97/MWh in 2023-25 (t 4.35) and £3.89/MWh in 2026 (t 2.25).
5. **Real traders hold this position.** 120 trading-only parties were open into cash-out in 2026, against 41 in 2020. The 27 largest had a gross gain of £3.71/MWh against the auction in 2023-25, but only 14 of them gained.
6. **Size is small.** Best at 15 to 20 MW: £111,000 to £117,000 a year before fixed fees. At 10 MW about £86,000. No profit at 50 MW.
7. **72% of the 2026 profit came after 1 October.** Five days made three quarters of that quarter's profit.
8. **Largest threat: regulation.** NESO is assessing a rule to match traded and physical positions; Elexon has asked that a non-physical trader's contracts net to zero. Consultations are expected in 2027.

## Why it pays and who loses
Generators and suppliers end the day with errors in output and demand. They settle these at the system price. Measured on 60 random days in 2023-25 from
[Elexon's party imbalance report](https://data.elexon.co.uk/bmrs/api/v1/market-reports/party-imbalanced-position-period) and final prices (`results/who_pays.csv`):

| Class (by metered volume) | Gross open position, GWh | Value against the auction price | £/MWh |
|---|---|---|---|
| Generators | 2,955 | -£12.7m | -4.30 |
| Suppliers | 2,354 | -£13.4m | -5.67 |
| Trading only | 869 | +£3.7m | +4.31 |

- This is the value of open positions against the auction. It does not prove that the auction price was wrong. It shows that those who are short or long by accident lose and those who choose it gain.
- The class is a reading of the sign of metered volume, not a registered role. Trading-only means no metered or reallocated volume.
- **Where the rule gains:** the auction clears too far from what forecasts and recent prices imply. The profit comes from choosing the side by hour. Selling every hour lost £0.31/MWh in 2023-25.
- **The rule agrees with other traders.** In 60 to 66% of hours traded, the largest traders' net position was on the same side. In those hours the rule made £7.32/MWh (2023-25). In the others it lost £4.01/MWh.
  Traders act closer to delivery, with more information, so this is not a usable signal. It does show that profits depend on being right early, not on being alone.
- **Concentration:** one party made 73% of the traders' gain in 2023-25. Without it the class made £1.43/MWh before costs.
- An Oxford simulation of 2021-24 finds that trader positions cut absolute imbalance by about 16 to 20% and lowered balancing costs ([Cary and Morstyn, arXiv 2610.28075](https://arxiv.org/abs/2610.28075)).

## Older-year or new-market test
`PLAN.md` was fixed before any older profit was computed. It was scored once.

| Line | Net | £/MWh | t | Double cost | Without best 5 days |
|---|---|---|---|---|---|
| **Main score** | £21,303 | 2.48 | **3.76** | £17,006 | £18,439 |
| With BSUoS added to every MWh | -£9,046 | -1.05 | -1.57 | | |
| Final settlement run | £20,862 | 2.43 | 3.71 | £16,565 | £17,998 |

| Year | 2017 (3 months) | 2018 | 2019 | 2020 | 2021 (to 24 June) |
|---|---|---|---|---|---|
| Net, main score | 3,223 | 11,624 | 4,567 | -875 | 2,764 |
| t | 3.4 | 5.2 | 3.1 | -0.4 | 0.7 |

- Volume 8,594 MWh. First half £18,112, second half £3,192. Sharpe ratio 2.0. Worst day -£3,804 (12 April 2021).
- **Data.** Auction prices to September 2020 come from Open Power System Data (ENTSO-E GB series). They equal 46 original N2EX files in all 8,060 hours compared.
  A public N2EX copy covers July 2020 to 24 June 2021 and equals the first series in all 2,209 shared hours. The clock check against the market index gives zero shift in every year.
- **Missing.** 25 June to 20 September 2021: no copy was found. Before October 2017: the market index in Elexon's API starts on 12 September 2016 and one year of training is needed.
- **Forced changes.** NESO's demand forecast was rebuilt from its daily turning points. Embedded solar and wind forecasts were dropped. The same changes on 2023-25 lower t from 4.69 to 4.07, so they do not flatter the older result.
- **Assumed.** ENTSO-E's demand forecast (used to January 2018) was public before 09:15. Its time stamp is not stored.
- **Control.** The same orders placed one week late also made £1.26/MWh (t 2.2) in the older years. The gain over them is £8,619 (t 2.3). So about 40 to 60% of the older profit needed the day's own information. In 2023-25 late orders made nothing.
- **BSUoS.** Generators and suppliers were liable "based on their energy taken from or supplied to" the system, by BM unit metered volume
  ([CUSC 14.29.4, CMP296/297 text](https://www.nationalgrid.com/sites/default/files/documents/CMP296%20297%20Legal%20Text.pdf); [formula in 14.30](https://neso.energy/document/185376/download)).
  Contract volume and imbalance do not appear. No text was found that names trading parties, so counsel should confirm it. BSUoS averaged £2.6 to £6.0/MWh in 2017-21 ([NESO data](https://www.neso.energy/data-portal/current-balancing-services-use-system-bsuos-data)).

## Where the profit comes from
First published prices. "2026" is the year already scored once and is marked used. Files: `results/by_*.csv`, `by_year_all.csv`.

| | 2023-25: £/MWh (t) | 2026 used: £/MWh (t) |
|---|---|---|
| Buy | 3.16 (2.7) | 5.15 (1.4) |
| Sell | 3.17 (3.5) | 3.49 (1.7) |
| Winter | 3.42 (2.8) | 8.75 (1.8) |
| Spring | 3.95 (3.0) | 1.53 (0.6) |
| Summer | 1.77 (1.1) | 1.49 (0.5) |
| Autumn | 3.37 (2.2) | 6.03 (1.6) |
| Auction price below £20 | 7.12 (2.9) | 10.29 (0.9) |
| Auction price £110 to £150 | 5.94 (3.2) | 2.47 (1.2) |
| Wind forecast above 12 GW | 3.62 (2.7) | 6.01 (1.6) |

- **Blocks.** All six four-hour blocks were in profit in both periods. In 2026 most of it came from 11:00 to 15:00 (£9.14/MWh). The evening peak hours were weakest.
- **Forecast error.** Wind output within 0.7 GW of forecast: £1.18/MWh. Over 2 GW below: £5.43. Over 2 GW above: £5.91. Outturn includes wind turned down by NESO, so "below" is not all forecast error.
- **System length.** In 2023-25 most profit (£23,230 of £33,739) came in hours that ended within 100 MWh of balance. These are the hours where a larger order would move the price most. In 2026 profit came in long hours, and short hours lost.
- **2022.** From October to December 2022 the rule lost £3,466. The first-phase figure of +£11,418 for "September to December 2022" depended on September.
- **2026 since October: £11,212 of £15,650.** The auction averaged £174/MWh, against £74 in the same quarter of 2025, and the average gap between system and auction price rose from £18 to £35/MWh. Purchases made £4,913 in October and £3,368 in November; sales made £4,119 in December.
  The best five days gave £8,304 (24 to 26 October, 15 November, 3 December). The median day made £38. January to September made £4,438.

## What each input is worth
2023-25, refitted without the input (`results/ablation.csv`). None of these was used to change the rule.

| Removed or changed | Net £ | £/MWh | t |
|---|---|---|---|
| Nothing | 33,739 | 3.17 | 4.7 |
| All forecasts | 18,777 | 2.00 | 2.3 |
| The auction price itself (one fixed side per hour, no price curve) | 23,633 | 2.16 | 3.1 |
| Past auction prices | 28,634 | 2.74 | 4.2 |
| Embedded solar and wind forecast | 29,661 | 3.01 | 3.9 |
| Demand forecast | 31,124 | 2.91 | 4.2 |
| Wind forecast | 33,330 | 3.14 | 4.6 |
| Outcomes two days back | 32,892 | 3.05 | 4.7 |
| Outcomes to 08:00 this morning | 34,067 | 3.18 | 4.7 |
| Gas and import flows | 33,679 | 3.18 | 4.8 |
| Calendar | 33,523 | 3.31 | 4.4 |
- **The two parts that matter are the forecasts taken together and the price-dependent curve.** Any one forecast can be lost. Four groups add nothing.
- **Models.** Ridge alone: t 4.9 in 2023-25 and 1.9 in 2026. Trees alone: 2.3 and 2.4. The blend is not better than the best part in either period, but it is steadier.
- **Threshold.** £0 to £5/MWh all pay in both periods (t 4.5, 4.6, 4.7, 4.3, 3.9, 3.3 in 2023-25). £2 was not a lucky point. At £10 there is nothing left in 2023-25.
- **Exit.** Leaving at the market index costs more than it saves: £0.99/MWh and t 2.2 at £1.50 cost. Half and half: £2.09 and t 3.8. Holding to cash-out: £3.17 and t 4.7. The index is an average price, not a quote.
- **Tight-day rule.** Without it t falls from 4.7 to 2.8 in 2023-25, because of 8 January 2025. In 2026 it changed little (£15,650 with, £14,513 without). It was written after that day was seen.

## Costs and price impact
| Charge | Amount | Status |
|---|---|---|
| Clearing, GB day-ahead spot (ECC) | £0.005/MWh, and €1,000 a year for a non-clearing member or £11,000 a year for direct access | [Published](https://www.ecc.de/fileadmin/ECC/Downloads/About_ECC_AG/Rules/Price_List/Current_Price_List/20260522_ECC_Price_List_084.pdf) |
| N2EX and EPEX GB trading fee and membership | Not found | EPEX sends price lists [on request](https://www.epexspot.com/sites/default/files/download_center_files/New%20Price%20List%20Guide.pdf) |
| Elexon notified volume and monthly charges | Names only; the amounts could not be read | [Schedule, live from 12 May 2026](https://bscdocs.elexon.co.uk/guidance-notes/schedule-of-main-and-sva-specified-charges) |
| Residual cash-flow charge | £0: it is shared by credited (metered) energy; zero for every trading-only party in the month checked | Measured |
| BSUoS since April 2023 | £0: only final demand pays | [NESO](https://www.neso.energy/industry-information/charging/balancing-services-use-system-bsuos-charges) |
| **Charged here** | **£0.50/MWh** | Assumed. About £3.70/MWh would use up the profit in 2023-25. |

**Own impact on the system price, measured.** The published settlement stack was rebuilt for the half-hours of 700 sampled trades. The rebuilt price is within £1 of the true one in 99.5% of them. The imbalance was then moved by the size of the order.

| Net imbalance before the order (MWh in the half-hour) | Buy 10 MW | Sell 10 MW | Buy 50 MW | Sell 50 MW |
|---|---|---|---|---|
| System long by over 100 | -£0.2 to -£0.4 | +£0.1 to +£1.1 | -£0.6 to -£1.5 | +£0.8 to +£1.9 |
| Long by 0 to 25 | -£1.6 | **+£14.2** | -£3.6 | **+£52** |
| Short by 0 to 25 | **-£8.3** | +£0.4 | **-£44.6** | +£3.9 |
| Short by over 100 | -£0.1 to -£0.2 | up to +£0.2 | -£0.9 to -£1.8 | +£0.3 to +£1.2 |

- Almost all impact comes from the 10% of half-hours within 25 MWh of balance, when the order turns a long system short or the reverse.
- It assumes that NESO accepts the same actions. If NESO changed its actions, the true impact could be larger or smaller.
- The auction moves by about £0.0026/MWh for each MW (from the slope of price on net demand). That is an estimate, not a reading of the order book.

## Size
First published prices, both impacts included (`results/size_profit.csv`).

| MW | 2023-25: £/MWh | £ a year | Sharpe | 2026 used: £ a year |
|---|---|---|---|---|
| 1 | 3.11 | 11,000 | 2.8 | 15,800 |
| 5 | 2.79 | 49,600 | 2.5 | 72,700 |
| 10 | 2.43 | 86,300 | 2.2 | 130,200 |
| 20 | 1.65 | 117,200 | 1.5 | 196,600 |
| 30 | 1.02 | 109,100 | 0.9 | 220,500 |
| 50 | -0.21 | -36,500 | -0.2 | 121,900 |

- **Working size: 10 MW.** Doubling to 20 MW adds a third to profit and doubles the worst day.
- **A size rule by regime is not possible the day before.** The share of half-hours within 25 MWh of balance is 7 to 15% in every wind, season, block and tightness group. A trader who could trade out near delivery would know more.
- **Capital per MW: about £58,000** on 95% of days, £22,000 on the median day. Elexon cover: 29 days of indebtedness, kept under 75% of cover ([Section M](https://testbscdocs.elexon.co.uk/bsc/bsc-section-m-credit-cover-and-credit-default)),
  at a credit price of £195/MWh ([proposed for 6 November 2026](https://elexon.co.uk/settlement/credit/all-news); outcome not read). Auction purchases are paid at once and Elexon pays about [29 days later](https://elexon.co.uk/settlement/credit).
  Exchange margin uses ECC's [£215 add-on for sales](https://www.ecc.de/fileadmin/Global/News/ECC/ECC_Circulars/2026/20260727_ECC_Clearing_Circular_No._54_GB_Delivery_Risk_Parameter_Update.pdf), read as £/MWh, for four days. The add-up is an estimate.
- **Return on that capital: about 21% a year at 1 MW and 14% at 10 MW** (2023-25, final prices), before fixed fees, staff and tail reserve.

## Bad days
The 20 worst days of 2023-26 lost £14,175, against a total profit of £49,389 (`results/worst_days.csv`).
- **14 of 20: bought before a surplus.** Nine ended with a system price below zero. Examples: Easter Monday, 10 April 2023 (-£1,285; system 1,445 MWh long); 1 July 2023 (-£987; wind output 4.1 GW under forecast, mostly because it was turned down).
- **6 of 20: sold before a shortage.** Examples: 23 June 2026 (-£1,227; system price £795 against £250 sold); 7 March 2023 (one hour cost £1,373 at £1,950/MWh); 14 October 2024 (-£637 in 7 hours).
- Losses come from many hours on one side, not one hour. 16 of the 20 days traded 13 MWh or more.
- **Tail.** Four hours sold at 1 MW with a £6,000/MWh system price would cost about £24,000, two years of profit. It has not happened in the data. The tight-day rule lowers the chance; it does not remove it.

## What would stop it
**Is it allowed today? Yes, on the documents read.** Elexon told the BSC Panel that a party "may deliberately incur an Energy Imbalance Volume" and that "This trading practice is allowed in the BSC rules"
([paper 294/09, 2019](https://www.elexon.co.uk/bsc/documents/groups/panel/2019-meetings/294-september/294-09-investigations-into-niv-chasing-in-gb-electricity-market-shadrack-nyarko/)).
- **Grid Code.** Its limits bind parties that submit physical notifications ([Ofgem 2014 assessment, 6.10](https://www.ofgem.gov.uk/ofgem-publications/87787/electricitybalancingsignificantcodereview-finalpolicydecisionimpactassessment.pdf)). A trader with no unit submits none.
- **REMIT.** It applies to every wholesale trade. Manipulation needs [no proof of intent](https://www.ofgem.gov.uk/sites/default/files/docs/2015/09/20150814_remit_open_letter_september_2015_0.pdf). No Ofgem text was found that treats an open position as manipulation by itself. Orders must be real, and no order may aim to move the auction or the system price.
- **Ofgem in 2014** noted the concern about "chasing NIV" and called it self-defeating, because it shrinks the imbalance (same assessment, 6.8 and 6.9).

**Current proposals.**
- NESO's [February 2026 paper](https://www.neso.energy/document/376966/download) proposes that physical notifications match traded positions and that trading stops at gate closure. Respondents mostly [opposed both](https://www.neso.energy/cfi-feedback-summary-reformed-national-pricing) (-0.7 and -0.5 on a scale of -1 to 1).
- Elexon's [reply of 14 April 2026](https://www.elexon.co.uk/elexondocuments/about/consultations/2026-consultations/elexons-response-to-nesos-reformed-national-pricing-call-for-input/) goes further: "a Non-Physical Trader with no MVRNs would be required to have ECVNs that net to zero". **That would end this trade.**
- NESO's expert panel asked on 30 June 2026 whether [pure non-physical traders would survive](https://www.neso.energy/industry-expert-panel-meeting-summary-30-june-2026). On 20 October it questioned whether the package is worth its cost. Government and Ofgem [plan consultations to inform decisions in 2027](https://www.neso.energy/document/389606/download).
- Stopping trading at gate closure alone would not affect this rule, which trades only in the auction.

**Numeric stop rule** (`forward.md`): stop at a drawdown of £5,000 per MW, or if 12 months end at or below zero. With the measured edge the first stops the rule wrongly in 2.6% of years. With no edge it stops it in 52% of first years.

## Improved versions
Reasons, rules and the choice test were written before they were run. Chosen on 2023-25 only, final prices, own impact included. 2026 is used.

| | 10 MW, 2023-25: £ (t) | 10 MW, 2026 used: £ (t) |
|---|---|---|
| Frozen rule | 238,300 (3.3) | 119,917 (1.8) |
| A: graded curve, risk size, final-price target | 243,301 (3.6) | 106,429 (2.0) |
| B: A trained on all years since 2016 | 318,051 (4.7) | 84,537 (1.7) |

- Both meet the choice test. **Neither gain over the frozen rule is significant** (difference t: A 0.3, B 1.2), and both made less in 2026.
- B's gain is mostly in 2023, when the frozen model had little history. In 2025 it made less than the frozen rule. Its advantage may be over.
- A is better mainly at larger size: £117,000 a year at 20 MW, against £103,500.
- Both go into the forward test as challengers. The frozen rule keeps the verdict.
- No second-auction leg was built. EPEX runs GB half-hourly auctions at [15:30, 17:30 and 08:00](https://epexspot.com/sites/default/files/2024-12/_Trading%20brochure%202024%20December%20%281%29.pdf); no public price history was found.

## Open questions
1. The true trading fee on N2EX and Elexon's volume charge.
2. Whether decay is under way. Third and fourth quarters of 2025, and the first three quarters of 2026, earned £1.2 to £2.4/MWh; trader positions doubled from 2021 to 2025.
3. Whether BSUoS was ever charged to a trading party. The older pass depends on it.
4. The late-order control made £2.10/MWh in 2026. Part of that year's profit may be a slow price trend.
5. The model form was chosen with 2023-25 in view, so those years flatter it. The older years and 2026 do not have this fault.
6. In the back-test, versions A and B train on final prices that would have arrived up to 14 months later. The first published price differs by £0.4 to £0.7/MWh on average, so the effect should be small. It was not measured.

## Next test
`forward.md`. First orders on 26 December 2026, verdict on 26 December 2028. At the unseen Sharpe ratio of 2.0, 24 months are needed for an 80% chance of t above 2. Comparisons made in this phase: see `trials.csv`.
