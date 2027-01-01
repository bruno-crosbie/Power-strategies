# gas_link: gas system state as an input of the auction model

Idea: gas plants set the GB price in most hours, so the gas network should carry information the auction misses.

## Model
Reference auction model (same features, ridge plus small trees, refitted monthly, labels to D-3) with two added daily inputs, and trained on 2016-20 as well
as 2021 on (gas inputs are zero before Dec 2021). The revision is the reference one.
- `lp`: forecast closing linepack (gas held in the pipes) of gas day D-1, less the last such forecast for D-2, in 10 mcm. A surplus goes with a longer power system and a lower system price.
- `dem1`: gas demand forecast for gas day D-1 less the last one for D-2, in 20 mcm. Both clipped at +-3.

## Result (GBP k, 10 MW)
| | net | t | Sharpe | halves | 2024 |
|---|---|---|---|---|---|
| Reference | 353 | 4.74 | 3.37 | 274 / 80 | 76 |
| Reference + gas | 382 | 4.93 | 3.56 | 297 / 85 | 86 |
| All years, no gas | 386 | 5.15 | 3.65 | 295 / 91 | 70 |
| All years + gas (submitted) | 419 | 5.42 | 3.93 | 321 / 98 | 81 |

Submitted: double cost 286, fill 1 worse 330, gain over reference 66 (t 1.50), correlation 0.85. Half-and-half with the reference: Sharpe 3.84; 4.63 and 2.98 by half against 4.11 and 2.50.
Gas alone adds 33 over the same model without it (t 2.13). Placebo: the gas inputs moved by 7 to 210 days, 12 runs, gave -24 to +16. Moved by one day, on the smaller model,
it kept 23 of 29.
The 2017-20 table cannot be scored: no gas system data before Dec 2021.

## Tried: 10 distinct settings, 13 logged runs (one repeat, one final confirmation); two more runs on the 2017-20 table crashed after their design line
Design Sharpe: both inputs in both stages 3.51; revision only 3.29 (loses); `lp` only 3.52; `dem1` only 3.57; gas price move and implied efficiency in the auction 3.35;
implied efficiency and new gas price in the revision 3.48.
Gas price version in both stages: 3.45, and on 2017-20 net 243, t 7.30, Sharpe 4.92 against 6.07 (gain -29, t -1.03).

## Failed
- Gas price moves (1, 7, 30 days): the sign changes between 2022-23 and 2024.
- Implied efficiency against its 30 or 45 day normal: no effect on sip-da or mid-da. Worked for sip-mid in 2018-19 only.
- Gas price move after the auction: t about -1 in the revision. The price is final too late for most hours.
- `tables/forecast` and `tables/tight` start June 2023 and carry no issue time, so they were not used.

## Timing
- Linepack (PUBOB30) and demand (PUBOB19) forecasts are issued hourly with a publication stamp. Used only if stamped by 09:00 UK on D-1, 15 minutes before the orders.
  Checked on four days by cutting the files at that time: inputs unchanged.
- Gas price used from 09:00 UTC next day (stamp 08:30 UTC). In summer that is after the auction, so D-3 is the newest. Within-day prices exist but are stamped next morning: not used.
- Carbon: auctions a day later, monthly averages a month later.
- Missing gas data is set to zero, which means normal.

## Doubts
- The two inputs were picked from ten after a look at correlations that showed 2024 as well. Their signs hold in all three sub-periods, but 2024 is not a clean confirmation.
- Gain over the reference is uneven: t 1.5, and half of the extra comes from more training years, which is not a gas effect.
- 2024 alone: the gas inputs add about 10 on either model, and the submitted model beats the reference by 5.
- Data is the re-published archive. Whether the stamps match what was visible live needs a forward check.
