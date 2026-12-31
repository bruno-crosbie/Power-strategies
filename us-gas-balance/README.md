# US gas balance

Models each part of US gas supply and demand and joins them into a storage forecast.
Page: https://bruno-crosbie.github.io/Power-strategies/us/balance/

| File | What it does |
|---|---|
| `RULES.md` | Settings and pass marks, committed before the test period was scored |
| `data.py` | Downloads: EIA monthly, weekly, outlook and hourly grid data, and NOAA state temperatures |
| `components.py` | Homes, businesses, power and industry by state or nationally, output, LNG, pipelines and the monthly balance |
| `weekly.py` | Weekly storage change from modelled heating, plant burn, frozen wells and holidays |
| `season.py` | Effect of each past winter's weather, and storage at the end of March and October |
| `gfs.py` | State temperatures from the NOAA GFS forecast for the latest days |
| `build.py` | Run by `.github/workflows/us-gas-balance.yml`. Scores old forecasts, records new ones and writes the page data |
| `test_build.py` | Checks that a recorded forecast is never changed and that late ones are refused |
| `results/` | Test forecasts (`*_test.csv`) and the live records (`*_forecasts.csv`) |

## Results
| Test | This model | Comparison |
|---|---|---|
| Weekly storage change, 207 weeks from January 2023 | 9.6 Bcf mean error | 12.2 weather only, 31.1 five-year average |
| Total demand, up to six months ahead, forecasts made from January 2022 | 3.01 Bcf/d | 3.38 EIA outlook (3.13 after later data revisions) |
| Storage withdrawal, same forecasts | 2.74 Bcf/d, failed | 2.22 EIA outlook, 2.61 five-year average |
| Total demand with actual weather | 1.72 Bcf/d, 1.9% | |

The storage path on the page therefore uses EIA's withdrawals and adds this model's weather effect. Of that effect, 71% was still
there at the end of March in past winters and none by the next October. The shares were measured on 10 or 11 years.

Gas prices are used only to measure responses to price. They are not stored here because reuse rights are unclear.
