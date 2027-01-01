# fleet: unit schedules, prices and accepted trades

Idea: room on running gas plant, price of the next 500/2000 MW up and down, battery schedule, accepted volumes and a self-dispatch surprise show how
steep the system price is on each side.

Method (fleet.py, entry.py)
- Hourly fleet state from the unit panel, lagged. Monthly ridge, 1500 days, labels to m - 3 days, for the distance of the system price above and below
  the trade price. The reference volume is divided by expected distance / GBP 25 (limited to 0.4-4), in the auction curve and in the revision.
- Revision forecast = half reference, half the same ridge with eight price-of-next-MW inputs.
- SIDES=False: the final model uses the sum of both sides. Separate sides did worse (below).

| Result | net | t | Sharpe | halves | double cost | fill1worse | gain (t) | corr | mixed |
|---|---|---|---|---|---|---|---|---|---|
| Design, reference | 353k | 4.74 | 3.37 | 274/80k | 227k | 269k | | | |
| Design, fleet | 348k | 4.89 | 3.49 | 261/87k | 225k | 264k | -5k (-0.37) | 0.98 | 3.46 |
| Design, control: fleet inputs zeroed | 344k | 4.82 | 3.43 | 261/83k | 225k | 263k | -9k (-0.72) | 0.99 | 3.41 |
| 2017-20, reference | 273k | 8.83 | 6.07 | 202/71k | 179k | 213k | | | |
| 2017-20, fleet | 280k | 8.47 | 5.72 | 202/78k | 173k | 210k | +8k (1.26) | 0.98 | 5.93 |
| 2017-20, control | 277k | 8.33 | 5.62 | 202/75k | 168k | 205k | +4k (0.66) | 0.98 | 5.88 |

Mixed Sharpe by design half 4.19 / 2.60 against reference 4.11 / 2.50. In 2024 alone: own 2.84, mixed 2.94, reference 2.99.
The panel starts in 2019, so 2017-20 equals the reference until about August 2019.

Variants: 37 explored on Oct 2022 - Dec 2023 (controls included), 5 logged score runs of 3 settings (the first two stopped on the old table by an index bug).
Chosen on 2022-23 as the highest Sharpe (4.00 against 3.82).
- Direction: fleet inputs in the revision ridge (all, price, system, room), in the auction model (price, system, room), and P(short) x rise + P(long) x fall.
  All earned less than the reference, except the price group at half weight (+2k).
- Size: fleet inputs lift the correlation of forecast and actual distance from 0.23 to 0.31, but the zeroed control sizes almost as well (3.92 against 3.94).
  Separate sides 3.81, squared distance 3.69-3.85.

Timing
- Schedule, limit, offers and bids: final at gate closure. Accepted volumes: Elexon indicative data, published after each half-hour. The download kept no
  publication times, so the 90 minute margin is an assumption for these. Metered output is published days later and is NOT used.
- Revision: hours that ended 90 minutes before, and the same hour a day earlier. Auction: same hour of D-2, and 00:00-08:00 UK of D-1.
- Harness leak test passed. It does not scramble the panel, so work/fleet/leak2.py does: no order moved on three days.

Doubts
- The gain in net is negative on design and the Sharpe gain is within noise. About half of it (3.37 to 3.43) comes from generic sizing without the fleet.
- Revision fleet inputs 1, 2, 4, 12 h older give Sharpe 3.44, 3.38, 3.32, 3.23. The result needs data that is 90 minutes old.
