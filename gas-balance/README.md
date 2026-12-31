# UK gas balance

A daily model of the UK gas system: heating, power station and industrial demand against UK and Norwegian fields, LNG, storage and pipelines. It shows how much supply is spare on a day, runs the rest of the winter, and measures what tightness does to gas and power prices.

Page: https://bruno-crosbie.github.io/Power-strategies/gas-balance/

## Results

The question, timing and pass marks were written in [`RULES.md`](RULES.md) before any model was fitted. The period from 1 October 2025 to 30 December 2026 was scored once. 3 of 9 marks were met (mark 2 of the rules has two parts).

| Mark | Result | Met |
|---|---|---|
| Unexplained gas under 2% of demand | 0.7% | yes |
| Demand error below National Gas | 11.2 against 7.8 million cubic metres | no |
| Average of both demand forecasts beats National Gas | 8.7, t -3.8 | no |
| Field supply error 3% below last known value | 1.1% below | no |
| LNG, storage and continent error 10% below last known value | 48% below | yes |
| 80% range holds 75% to 85% of days | 79% | yes |
| Gas price rises when need is above forecast, t above 2 | t +0.6 | no |
| Forecast predicts the next price move, t above 3.2 | t +1.9 | no |
| Tightness adds to the power price beyond gas cost, wind and demand, t above 2 | t -1.6 | no |

After the test, the European gas price was added to the price question (`europe_price.py`). Each 10 million cubic metres needed above forecast then lifted the UK gas price by 0.3%, t +4.7 before October 2025 and t +3.7 after. This was not in the rules and needs new days to confirm it.

Rest of winter 2026/27, from stocks on 31 December 2026: 1.5% chance of a shortage and 8% chance of a day with less than 72 million cubic metres spare. Losing the Langeled pipeline for the whole period raises the chance of a shortage to 34%. These figures are before any price response.

## Changes made after results were seen

- The winter model counted the empty Rough store as usable space. This was found on winter 2025/26 and corrected, so that winter is not a clean check.
- Published stock totals that jump further than gas can flow in a day are replaced by the last good value. This was done before the unseen period was scored.

## Run

```
pip install -r requirements.txt
python fetch.py            # National Gas data, about 40 minutes because of the request limit
python fetch_power.py      # gas price, generation, temperature, power price
python weather_years.py    # station temperatures since 1975
python build.py            # one row per gas day
python study.py choose     # settings, on October 2024 to September 2025
python study.py score      # all marks
python winter.py           # rest of the winter
python europe_price.py ttf.json
python export.py           # files read by the page
```

The power station forecast reads the wind, solar and demand history of `weather-engine/` (`history2_noon.parquet`), placed in `gas-balance/data/`. The European price file is for private use and is not in the repository. National Gas publishes five rolling years, so older days cannot be downloaded again. Raw data is not committed.

## Sources

National Gas Transmission data portal, Office for National Statistics (Open Government Licence v3.0), Elexon Insights (contains BMRS data © Elexon Limited copyright and database right 2026), NOAA GHCN-Daily, Natural Earth.
