# network: wind switched off in Scotland. Verdict: cut

Idea: the operator's wind forecast ignores wind it will switch off, so metered wind looks "short" for a known reason. Separate that part from the real wind error.

Method (entry.py, revision only, auction = reference): expected shortfall of metered wind given the 8.5 h forecast (hinges at 4, 8, 12, 16 GW, ridge, last 180 days,
monthly). It replaces the wind level, and the wind error keeps only what the shortfall does not explain. Then the reference ridge, mix and position rule.

| | net | t | Sharpe | halves | Sharpe by half | double cost | fill 1 worse | gain (t) | corr | mixed Sharpe (halves) |
|---|---|---|---|---|---|---|---|---|---|---|
| Design, reference | 353k | 4.74 | 3.37 | 274k / 80k | 4.11 / 2.50 | 227k | 269k | | | |
| Design, this | 384k | 4.89 | 3.55 | 307k / 77k | 4.47 / 2.36 | 259k | 301k | +31k (0.95) | 0.96 | 3.51 (4.36 / 2.44) |
| 2017-20, reference | 273k | 8.83 | 6.07 | 202k / 71k | 8.92 / 3.25 | 179k | 213k | | | |
| 2017-20, this | 263k | 8.47 | 5.79 | 198k / 65k | 8.63 / 2.96 | 174k | 208k | -9k (-2.08) | 0.99 | 5.96 (8.82 / 3.12) |

Fails the keep rule: the mix is below the reference in the second half. All of the gain is Oct to Dec 2022 (+38k); every later quarter is between -5k and +3k.

## Variants: 15 scored on profit (own script), this one sent to the bench (3 logged runs of the same model, two stopped on the old table)
Design Sharpe alone / mixed with the reference. Reference 3.37.
- Revision, inputs added: expected shortfall 3.12/3.25; network tightness of last week 3.21/3.30; both 3.03/3.22; expected MW off scaled by the last 14 days + tightness 3.01/3.23;
  flow above limit at B4-B6 3.36/3.37; 24 h corrected error 3.23/3.31; shortfall x recent imbalance 3.28/3.34.
- Revision, inputs replaced: corrected error for raw error 3.31/3.35; that + shortfall 3.07/3.23; that + 24 h error + shortfall + tightness 2.92/3.17; shipped 3.55/3.51.
- Revision on network inputs only 1.09/2.52; with imbalance inputs too 2.37/3.01.
- Auction: + tightness 3.32/3.36; + tightness, MW off and shortfall 3.21/3.32.
Before those, 11 inputs were screened against the reference's errors by year, and profit was split by fifths of 4 inputs. No input had the same sign with t above 2 in two design years.

## What was learnt
- The physics is there: at the same table, expected MW off explains actual MW off with correlation 0.71 at both stages (2023-24).
- High expected shortfall goes with system price above MID in every year 2017 to 2024 (t -2.7 in 2024), but the reference already has it through the wind level: nothing is left in its errors.
- The network effect on the imbalance is small: wind off and gas on cancel.

## Data and timing
- plants/panel has no wind units. Before June 2023 MW off was approximated by accepted trades of recorded units minus 2 x imbalance (correlation 0.67 with actual in 2023-24, mean too low).
- network/half_hours starts June 2023, so flow and limit inputs rest on 19 months and could not be chosen on Oct 2022 to Dec 2023 alone.
- In the trials, actions were used two UK dates after delivery. Flow and limit only for hours 04 to 22 UK (cut 19:30 D-1 or later). That 17:00 time cannot be proved for old dates.
- Shipped model needs only windB and windo from the table, metered wind at the reference's 11 h lag.

## Doubts
- Chosen as best of 15, with 2024 and 2017-20 printed in the same tables, so those years are not untouched confirmation. They point against it anyway.
- Bench fault: a revision-only entry fails on the old table, because B["qa"] is not cut to the shortened index. Avoided here by returning B["D"] from auction().
