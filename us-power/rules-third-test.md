# Third test: selective day-ahead selling. Rules fixed before scoring (25 December 2026)

Idea: day-ahead power usually costs a little more than real-time power, because buyers pay to avoid spikes. A model picks the hours and prices where that premium is large, and the strategy stands aside in the weather that causes spikes.

- Search: about 250 versions were compared on prices already seen (January 2022 to 23 June 2025), so the seen result below is flattered by selection.
- Markets: ERCOT, ISO-NE, MISO and CAISO, 14 trading hubs. PJM and SPP prices after June 2025 are not reachable. NYISO is left out because its bids close at 05:00 Eastern, before the 06:00 UTC weather forecast is complete in summer. NYISO is reported separately.
- Test period: 24 June 2025 to 19 December 2026. MISO and CAISO prices in this period have never been used. ERCOT and ISO-NE prices were used once, for the second test and the New England premium.
- Inputs known when bids close: the 06:00 UTC weather forecast of the day before, load, wind and solar forecasts built from it, day-ahead prices to the day before delivery, and real-time prices and demand to two days before.
- Model 1 forecasts the size of the usual gap between the two prices (sigma) without using the auction price.
- Model 2 forecasts the gap for each possible auction price. It is constrained to rise with that price, so the rule can be sent as an ordinary limit offer.
- Trade: offer 1 / max(sigma, 15) MW at the lowest price where the forecast gap exceeds the cost by $0.50/MWh. (Corrected before scoring: the first draft said $1, but the version tested on seen prices used $0.50.) No buying. Hours are independent.
- Stand aside for the day in a market when forecast heating need, cooling need or peak net demand is in the top 10% of all earlier days.
- Training: LightGBM, pooled over markets, two seeds averaged, refitted at the start of each half-year on earlier data only (seven markets to June 2025, five after). First fit for this test uses data to 21 June 2025.
- Cost: $0.50/MWh in ERCOT, MISO and CAISO and $1.00/MWh in ISO-NE. Each market has equal weight and each hub in a market has equal weight.
- Pass marks: t above 2 on daily profit (Newey-West, 5 lags), profit in at least three of the four markets, and profit without the best five days.
- Also reported, not pass marks: $1/MWh cost everywhere, no stand-aside rule, selling every hour with the same sizes, NYISO.

Note added after scoring, 25 December 2026: the first scoring used a file with no weather inputs after 27 February 2026. It was corrected and rescored the same day with the rule unchanged. Both results are in `README.md`.
