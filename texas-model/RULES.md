# Rules, fixed before the test was scored

Written 31 December 2026, before any price from July 2025 onwards was compared with the model.

## Question

Can the Texas (ERCOT) power price be rebuilt from the offers that power stations and batteries really made, and does that help to forecast prices and
to say in advance which hours will be tight?

## Periods

| Period | Use |
|---|---|
| Jan 2023 to Sep 2024 | first fit (offers start 24 January 2024) |
| Oct 2024 to Jun 2025 | choices of form and settings |
| 1 Jul 2025 to 26 Dec 2026 | test, day-ahead. Offers are published 60 days late, so the explaining run ends on 1 November 2026 |

Models are refitted every quarter on the past only. Form and settings stay fixed. Texas prices to 19 December 2026 were already used by other studies in
this repository, so the period is new to this model but not to the project. A pass is weaker evidence than a pass on unused prices.
The market design changed on 5 December 2025, when energy and reserves began to be bought together. Results are also shown before and after.

## Runs

- **Explain:** the offers of the hour itself are cleared against the generation that was needed. Compared with ERCOT's system lambda, the energy price before
  local network charges, at each quarter-hour.
- **Forecast:** what was public at 09:00 Central the day before delivery: the 06 UTC weather forecast, demand, wind and sun to the end of two days before,
  offers of 62 or more days before, the Henry Hub price of two days before, and auction prices to the day before.
  Compared with hub average prices, hourly. 200 draws of forecast error give the odds of a price above USD 100 and USD 200.

## Pass marks

1. **Explains prices:** rank correlation of at least 0.85 with system lambda, and mean absolute error in hours under USD 200 at least 25% below
   a plain gas plant cost (one efficiency and one markup, fitted on the same hours).
2. **Forecasts the auction:** mean absolute error below both the last auction and a linear regression with the same inputs. (The regression was ahead in development.)
3. **Adds to a statistical model:** boosted trees given the stack outputs have an error at least 2% below the same trees without them, t above 2 on daily differences.
4. **Tight hours** (real-time hub price above USD 100): the stack's own odds rank hours better (area under the curve) than a logistic model of net demand, hour, gas and
   yesterday's price; and adding the stack to that logistic model lowers its Brier score, t above 2.
5. **Trades:** 1 MW bought in the auction when it clears more than USD 10 below the forecast, or sold when more than USD 10 above, closed in real time. The forecast is the average of
   the level-corrected stack and trees fitted on real-time prices. After USD 1/MWh of cost: t above 2 on daily profit and positive without the best five days.
   The project's own bar for a real edge is t above 3.2.

## Settings fixed in development

- Offers averaged over 28 days, gas offers moved with 0.8 of the change in Henry Hub, commitment fitted on 400 days.
- Six stack settings chosen from 60 random sets by the score of the price distribution: `Q0` in `stack.py`.
- Forecast error scaled by 0.7, and a further 1.2 GW of plant error. Five combinations were tried.
- Level correction: 0.75 of the recent gap between auction and stack in six parts of the day, half-life four days.
- Trade: six signals and three thresholds were tried. None was significant in development (best t 0.88).
