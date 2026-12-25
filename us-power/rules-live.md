# Live paper trade: California day-ahead selling

Fixed on 25 December 2026, before the first live day. Changes after the start are recorded at the bottom.

- Market: California (CAISO), hubs SP-15 and NP-15. Virtual supply: sell day-ahead, buy back at the average of the four 15-minute real-time prices of the hour. Simulated only.
- Models: fitted on all data to 23 December 2026 with the third-test settings, saved in `live/models/`, and never refitted during the trial.
- Inputs: the 06:00 UTC NOAA forecast of the day before delivery, day-ahead prices to the day before delivery, and real-time prices and demand to two days before.
- Offers: up to 50 MW at each hub in each hour, 50 x 15 / max(risk, 15). The limit is the lowest auction price at which the forecast gap exceeds $1.00/MWh.
- Stand aside for the day when forecast heating, cooling or peak net demand is in the top 10% of all days since 2021.
- Timing: offers must be recorded in the repository before 09:50 Pacific on the day before delivery. The market closes at 10:00. Recorded offers are never changed. A day with none is logged as missed and stays missed.
- If the newest demand or real-time prices are late, offers are made from older values close to the deadline and the day is marked.
- Charges: $0.75 for each MWh sold.
- Comparison: the same sizes sold in every hour of every day at any price.

## Review

- After 365 scored days, the strategy passes if profit after charges has a t-statistic above 2 (Newey-West, 5 lags), stays positive without the best five days, and is above the comparison per MWh.
- Interim figures are shown but decide nothing.
- The paper trade does not model price impact, collateral or the operator's bid limits.
