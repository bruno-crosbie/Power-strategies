# Test rules: European gas storage and LNG model
Written 31 December 2026, before any forecast was scored.

## What is forecast
EU gas in storage on 31 March (TWh, GIE AGSI+ EU aggregate). Forecasts are made at the start of November, December, January,
February and March. Each uses storage, LNG and pipeline data to the day before, and weather to the day before.

## Winters
- Development: 2018-19, 2019-20, 2020-21, 2021-22 (20 forecasts). All choices between versions are made here.
- Unseen: 2022-23, 2023-24, 2024-25, 2025-26 (20 forecasts). Scored once, with the version chosen on development.
- Prior knowledge: a similar public model (github.com/jacksonfraser-aero/eu-gas-balance) was read first. It reports drawing
  too much gas in six of its seven winters. So the unseen winters are not fully unknown.
- Coefficients are fitted only on winters before the one forecast. LNG data are used from October 2015.

## Balance
storage draw = demand + net exports - domestic production - pipeline imports - LNG send-out.
The "call" is storage draw + LNG send-out: gas that storage and LNG must supply together after pipelines.

## Baselines
- B1: average fall from the same date over the previous five winters, in percentage points of capacity.
- B2: last winter's fall from the same date.
- B3: B1 scaled by the last 30 days' fall relative to its own five-year average (limited to 0.5 to 2 times).

## Model versions (all with normal weather from past winters, adjusted for warming)
- V1: call regressed on heating degree days (today and yesterday), wind, weekend, holiday and month. The level is the average
  error over the last 60 days. LNG is held at its last 30-day average.
- V2: V1 with the level pulled halfway back to the average level of the previous two winters.
- V3: V1 with LNG moved by the average seasonal change of the previous three winters.
- V4: V1 with a storage fullness term.
- V5: V3 with the V2 level.
The version with the lowest average absolute error on development is retained.

## Pass marks on the unseen winters
1. Average absolute error at least 10% below the best baseline. The best baseline is the one with the lowest unseen error.
2. The 80% range holds between 65% and 95% of outcomes.
3. Average error (bias) within 3 points of capacity.
Results are reported whichever way they fall. Ranges come from weather replays plus LNG and level errors measured on earlier winters.

## Secondary checks, no choice depends on them
- Error split: the same forecasts with actual weather, with actual LNG, and with both.
- Ten-day GFS forecasts as issued, for winters 2021-22 on: does using them lower the error?
- Countries: end-March level of nine countries given the EU forecast, against each country's own five-year average fall.
- LNG allocation: monthly share of US cargoes going to Europe against the Asia minus Europe price gap one month earlier. Fitted to
  2023, scored from January 2024 to October 2026 against last month's share and against a constant share.
- Trading: weekly change in the forecast of end-March storage against the TTF front-month return over the next five trading days, November to
  March, winters 2021-22 on. A useful signal needs |t| above 3.2, the mark used elsewhere in this project.

## Choice made on development (before the unseen winters were scored)
V5 retained: average absolute error 60.9 TWh, against 81.8 for B1, 87.4 for B3 and 124.1 for B2. V1 71.5, V2 64.2, V3 66.2, V4 71.5.
