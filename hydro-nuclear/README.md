# French nuclear and European reservoirs

Page: https://bruno-crosbie.github.io/Power-strategies/hydro-nuclear/

## Summary
Weekly forecasts, 1 to 26 weeks ahead, of French nuclear availability and of reservoir levels in seven countries. Rules, split and marks were committed before scoring (`RULES.md`). Test: January 2025 to December 2026.

| Test | Result | Mark | Passed |
|---|---|---|---|
| Nuclear availability, 4 to 13 weeks ahead | Mean miss 1.86 GW against 5.25 GW declared (65% lower, t 8.5) and 2.34 GW for the declared figure less its usual error (21% lower, t 2.6) | 5% and t 2 | Yes |
| Reservoir level, seven countries | Mean miss 3.75% of capacity against 4.27% (12% lower, t 2.4). Austria was worse | 5% and t 2 | Yes |
| Price forecast with both | France 0.8% worse, southern Norway 1.5% better (t 0.3) | t 2 in both | No |
| Three weekly trades | +£1, −£33, +€23 per unit; t 0.03, −1.07, 0.6 | t 2 | No |

## Method
- **Nuclear.** All 71,660 versions of RTE's outage notices are read as they stood on each Thursday. Each declared outage is moved, extended or cancelled in 300 simulated paths, using what happened to similar outages in the previous four years. Outages not yet announced are drawn from the same season of past years. The declared figure is too high for both reasons.
- **Reservoirs.** Snow and rain at about 200 stations feed a snow store that melts with temperature. The weekly level change depends on released water, season and level. It is run forward with the weather of each of the past 20 years.
- **Prices.** Nuclear is measured against gas plant cost with demand, wind, sun, season and year held. Reservoirs are measured against the German price.

## Findings
- One GW of lost French nuclear raised the French price by about 2% of gas plant cost in both periods. The links to neighbouring prices changed sign or faded in 2025 and 2026.
- One TWh missing from Norwegian reservoirs raised the southern Norwegian price by about 2% of the German price in both periods. Sweden and Austria also held. Switzerland and Italy did not.
- With nuclear known exactly, the price forecast would improve by about 5% in France (later check).

## Limitations
- No free French, German or Nordic forward prices were found, so only GB power and Dutch gas were traded.
- The reservoir test assumes station weather is known two days later. With the last eight weeks missing the gain is 3% (t 0.8). Live gaps are three to nine weeks and are filled with normal weather.
- EU carbon before 2023 is partly estimated from UK carbon.
- Swiss reservoir data from BFE stops on 27 September 2026.
- About 20 price model versions were compared on data before 2025. Earlier forms, which learnt nuclear and reservoir effects directly in the forecast, did worse than no information.
- The average error of the declared figure in 2025 and 2026 was seen before the test. The model was selected on 2019 to 2024 only.

## Files
`fetch.py` downloads · `nuclear.py`, `hydro.py`, `prices.py`, `trade.py` models and tests (add `test` for the test period) · `checks.py` later checks · `export.py` page data · `live.py` weekly record, run each Friday by `.github/workflows/hydro-nuclear.yml` · `data.py` research inputs, with local paths to copies that are not redistributed

## Sources
RTE notices through github.com/jms-drn/euro_power_intel. NVE, BFE, energy-charts.info (ENTSO-E, CC BY 4.0), with github.com/LTBK23/hydro_overview_for_PyPSA-Eur as history and fallback. NOAA GHCN-Daily. Prices from ENTSO-E and Elexon, Dutch gas from an unofficial copy: no price is stored here.
