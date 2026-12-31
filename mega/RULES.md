# One GB power strategy: rules fixed before any result

Written 26 December 2026, before the combined strategy had been run on any period.

## Aim
One set of positions for each hour of GB power, built from the parts of the earlier work that held up, with one position limit, one cost
model and one adaptive layer. It replaces five separate models that can hold opposite positions in the same hour.

## Stages
| Stage | Decision time | Trade | Price paid |
|---|---|---|---|
| 1. Auction | 09:15 UK, day before | price-volume curve in the N2EX auction | auction price |
| 2. Revision | 8.5 h before the hour | hold, close, add or reverse, given the position from stage 1 | market index (MID): the whole averaging window lies after the decision |
| 3. Late revision | 90 min before the hour | same | MID moved against the trade. MID already contains earlier trades, so the fill is MID + 0.84 x (new forecast - stage 2 forecast), 0.84 being the highest value measured in the power desk search |

What remains is settled at the system price (latest settlement run). Position limit 10 MW net in every hour, at every stage.

Stage 3 is reported as a separate line and is not part of the main result, because its fill price is estimated.

## What each earlier piece supplies
Auction rule (stage 1 and its curve); weather engine (gap between its forecast and the operator's, and expected miss); supply stack
(price forecast at 09:00); outage notices (capacity lost since the auction); imbalance models (stages 2 and 3); adaptation study
(updating and stopping). The battery needs an asset, so it is shown beside the trading result and never added to it without saying so.

## Costs
GBP 0.50/MWh into the auction, GBP 1.00/MWh within the day, both also doubled. Own impact on the system price from the measured table in the
power desk search (by net imbalance and size), and GBP 0.0025/MWh per MW on the auction price.

## Periods
| Period | Use |
|---|---|
| Oct 2022 to Dec 2024 | every choice |
| Jan 2025 to 23 Dec 2026 | scored once. Prices already used by earlier studies here, so a pass is weak evidence |
| Oct 2017 to Sep 2020 | scored once. Stage 2 has never been run on these years. Stage 1 has (t 3.76), so only the gain from stage 2 is unseen |

In the older years there is no weather engine, embedded solar forecast, indicated imbalance, outage notice or stack, so those inputs are
absent. The older test covers the core of the method, not the extra inputs.

## Choices, all made on Oct 2022 to Dec 2024
An addition is kept if it raises daily net profit at 10 MW in both halves of the choice period and the t of the daily gain is above 1.
Otherwise the simpler form stays. Order: (1) stage 1 inputs: none, weather, stack; (2) stage 2 inputs: none, weather, outages, expected gain
from stage 1; (3) stage 2 full size at an expected gain of GBP 5, 10 or 20/MWh; (4) memory of stage 2: 365, 730 or 1,500 days, or the three
mixed by recent error; (5) adaptive scale: none, or the slope of outcome on forecast over the last 180 or 365 days, held between 0 and 1.
All runs are listed in `results/trials.csv`.

## Marks
1. **2025 to 2026:** net profit positive in both years, t of 2 or more, positive at double cost and without the best five days.
2. **Combining pays:** higher Sharpe ratio than stage 1 alone on 2025 to 2026.
3. **Unseen, Oct 2017 to Sep 2020:** the gain from stage 2 over stage 1 alone is positive with t of 2 or more.
4. **Against the present paper book** (five models at their live weights): higher Sharpe ratio, Jul 2025 to Nov 2026.

A failed mark is reported as failed. No setting changes after the scores are seen; anything tried later is labelled as such.

## Stops
Position scale falls to zero by itself when forecasts stop predicting (choice 5). Hard stops: fall of GBP 50,000 from the highest point at
10 MW, or a rule that makes a trader's contracts net to zero.

## Second round, written after the scores above and before it was run
One improvement is tried, because ten years of inputs now exist: train both stages on all years since 2016 instead of the last 1,500 days
(stage 1) and 365 to 1,500 days (stage 2, as a fourth member of the mix). Embedded solar and wind in the older years are the operator's output estimates, so the
models learn the relation without the forecast error. Same rule for keeping it, on October 2022 to December 2024. 2025 to 2026 has been
seen, so its figure for the second version is a comparison and not a test.
