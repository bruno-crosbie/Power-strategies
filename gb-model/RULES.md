# Rules, fixed before the test was scored

Written 26 December 2026, before any 2025 or 2026 price was compared with the model.

## Question

Can a supply stack of the GB market, built from public data, explain and forecast half-hourly prices, and does it add anything to the
existing models in this repository?

## Periods

| Period | Use |
|---|---|
| Jan 2022 to Dec 2023 | first fit |
| Jan to Dec 2024 | choices of form and settings (validation) |
| 1 Jan 2025 to 24 Dec 2026 | test |

In the test the parameters are refitted at the start of each quarter on the 24 months before it. Form and settings stay fixed.
Other studies in this repository have already used 2025 and 2026 prices. The period is new to this model but not to the project,
so a pass here is weaker evidence than a pass on unused prices.

## Two runs

- **Explain:** outturn demand and wind, actual prices of neighbouring countries, gas price of the day. Compared with the within-day market
  index, half-hourly. This measures how well the stack describes the market. It is not a forecast.
- **Forecast:** only what was known at 09:00 UK on the day before delivery: weather engine forecasts of wind and demand (09:00 issue), unit
  availability published two days ahead, the gas price of two days before delivery, and past prices. Compared with the N2EX day-ahead auction, hourly.

## Pass marks

1. **Explains prices:** R squared of at least 0.70 on the test, and mean absolute error at least 25% below a plain gas plant cost
   (one efficiency and one markup, fitted on the same data).
2. **Forecasts prices:** mean absolute error below both the last known price for the same hour and a linear regression on the same inputs.
3. **Adds to a statistical model:** boosted trees given the stack outputs have a mean absolute error at least 2% below the same trees without
   them, with a t value above 2 on daily differences.
4. **Trades:** buy or sell 1 MW in the auction when the forecast gap is above a threshold chosen on 2024, closed at the market index.
   After 1 GBP/MWh of cost: t above 2 on daily profit, and still positive without the best five days.
5. **Helps the imbalance model:** stack outputs (margin, slope, gap to the market) added to the existing imbalance model raise profit with t above 2.

Failures are reported with the passes. If marks 3, 4 and 5 all fail, the model is kept as an explanation tool only.

## Settings fixed on 2024, before the test

- Fit: 100 days sampled from the 24 months before each quarter, volume weight 0.05, prior weight 0.1.
- Two forms of the scarcity premium were tried on 2024. They were within 2% of each other. The steeper one was kept.
- Level correction: half of the stack's mean error over the last seven auctions.
- Trade: stack with level correction, threshold 10 GBP/MWh. Ten combinations of signal and threshold were tried on 2024.
