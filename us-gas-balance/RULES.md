# Rules, written before the test period was scored

Written 31 December 2026. Settings below were chosen on the development years only.

## Weekly storage change
- Development: weeks ending January 2020 to December 2022. Test: January 2023 to 18 December 2026 (207 weeks), scored once.
- Parts model: Kalman regression of the reported change on modelled heating demand, plant gas burn, freeze degree-days and holidays,
  with a drifting level (variance 10 a week), two seasonal harmonics and measurement variance 100.
- Final forecast: 0.6 x parts model + 0.4 x the existing weather-only model (`us-gas/`, unchanged).
- Weather in the test is observed state weather. A live forecast has slightly worse weather for the last few days.
- Pass marks: (1) lower mean absolute error than the weather-only model, with a t-statistic above 2 on the weekly difference in
  absolute error; (2) the 80% range holds 72% to 88% of weeks. The range is the 0.8 quantile of the last 60 errors in the same season.
- The weather-only model has already been scored on these weeks. The parts model and the blend have not.

## Monthly balance
- Development: forecasts made January 2016 to July 2021. Test: forecasts made January 2022 to September 2026, for the month of the
  forecast and the five after it, up to September 2026. Scored once.
- Each forecast uses gas data up to three months before its date, weekly storage and plant output to the month before, normal
  weather from the forecast month on, and EIA's outlook of that month for output growth and LNG.
- Storage forecast: half the model's withdrawal and half the five-year average withdrawal of the same month.
- Benchmark: EIA's Short-Term Energy Outlook published in the same month, and the five-year average.
- Pass marks: (3) total demand error below EIA's; (4) withdrawal error no more than EIA's; (5) with actual weather, total demand
  error below 2.5% of demand.
- Known bias: history here is as revised today, while EIA worked with first estimates. Results are therefore also shown with each
  EIA forecast shifted by the later revision of its last historical month.
