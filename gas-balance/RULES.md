# Rules, written on 31 December 2026 before any model was fitted

## Question
Is Great Britain short of gas on a given day, which supply fills the gap, and what does that do to gas and power prices?

## Data and timing
- One row per gas day (05:00 to 05:00). Energy in GWh per day. Source: National Gas, gross energy. Published history starts on 27 December 2021.
- A forecast for gas day D is issued at 16:15 on D-1. It may use metered flows up to D-2 (published at noon on D-1), stocks published by 16:00 on D-1, the weather
  index forecast published at 15:15 on D-1, and the wind, solar and power demand forecast of the weather engine made at noon on D-1.
- The gas price of D-1 is published after 16:15, so the last known price is D-2.
- National Gas publishes its own demand forecast at 16:15 on D-1. It is the benchmark for demand.

## Periods
| Period | Use |
|---|---|
| 27 December 2021 to 30 September 2024 | fit |
| 1 October 2024 to 30 September 2025 | choose between versions |
| 1 October 2025 to 30 December 2026 | unseen, scored once, refitted at the start of each quarter on all earlier days |

National totals quoted in the National Gas Winter Review 2026 (407 mcm on 5 January 2026) were read before these rules. Gas and power prices of 2025 and 2026 were used
by other studies in this repository. The flows were not.

## Pass marks for the unseen period
1. **Balance.** Supply plus withdrawals minus demand, exports, injections and linepack change leaves less than 2% of demand unexplained on average.
2. **Demand.** Mean absolute error for total demand on D is lower than that of National Gas. Second mark: the average of both forecasts beats National Gas alone with t above 2.
3. **Inflexible supply** (UK fields and Norway): error at least 3% below the last known value.
4. **Flexible supply** (LNG, storage and the continental pipelines together): error at least 10% below the last known value.
5. **Range.** The 80% range for the call on flexible supply holds 75% to 85% of days.
6. **Gas price.** On days when the call on flexible supply is higher than forecast, the gas price rises: slope positive, t above 2.
7. **Trade test.** The forecast change in tightness predicts the next price move: t above 3.2, the mark used across this repository. A pass is not expected.
8. **Power price.** The model's tightness adds to an explanation of the daily power price that already holds gas cost, wind and demand: t above 2.

All marks are reported, passed or not. The t values use Newey-West errors with 7 lags.
