# Second test: rules fixed before prices after 23 June 2025 were opened (25 December 2026)

Question: does the predictable part of the operator load error pay in ERCOT and New England?

- Markets: ERCOT North hub settlement prices (ercot.com) and ISO-NE Internal Hub prices (iso-ne.com).
- Test period: 24 June 2025 to the last day with final prices in December 2026. Scored once.
- Signal: LightGBM forecast of actual demand minus the operator's day-ahead forecast. Inputs are the 06:00 UTC weather forecast of the day before, the calendar, and demand and operator errors to the end of two days before delivery. The operator forecast for the delivery day is not an input, because its publication time is not confirmed.
- Trade: ridge regression of real-time minus day-ahead on the signal and on the signal times expected net demand, per market, refitted each quarter on earlier data. Buy day-ahead if the forecast is above $1/MWh, sell if below -$1/MWh, otherwise no trade. 1 MW, four blocks a day, $1/MWh cost.
- Pass marks: t above 2 on daily profit (Newey-West, 5 lags), profit in both markets, and profit without the best five days.
- Check on the mechanism, not a pass mark: regression of the spread on the predicted and unpredicted parts of the error, as in the first test.

Twelve versions were compared on prices already seen (July 2022 to 23 June 2025). None had a t-statistic above 1.0. This version made $1.10/MWh, t 0.9, and -$0.10 without the best five days, so a pass is not expected. It was kept over versions with slightly higher t-statistics because it needs no operator forecast for the delivery day.
