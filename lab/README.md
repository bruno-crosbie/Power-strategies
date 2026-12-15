# Trading Lab (interactive page)

`docs/lab/` is a static page served by GitHub Pages at https://bruno-crosbie.github.io/Power-strategies/lab/.
All model fitting and backtesting runs in the browser (plain JavaScript, no libraries):

| Tab | What runs in the browser |
|---|---|
| Imbalance | L2 logistic regression: gradient descent (animated) and Newton's method (walk-forward, monthly refit), trade pricing, backtest, calibration, cost and parameter maps |
| REMIT | variant E's rule and the shared scorer (50 MW cap, £10k daily stop), event study, single-outage pricing |
| Weather fade | animated least-squares fit, decile analysis, fade rule backtest |
| Portfolio | weighted sum of the five live models, animated exhaustive weight search under a drawdown limit, rotatable 3D Sharpe/P&L/drawdown surface over two weights with an animated hill climb, monthly walk-forward (data: `portfolio/live.py`) |

The data files in `docs/lab/data/` are snapshots made by the scripts here:

```
python imbalance/data.py && python imbalance/features.py && python lab/export_imbalance.py
REMIT_DATA=path/to/remit/data python lab/export_remit.py
python lab/export_weather.py path/to/weather_features.parquet   # from weather-fade/day-ahead/features.build()
python lab/export_weather_flow.py            # round-3 pipeline animation, full history (run after live.download())
python lab/export_weather_flow.py --recent   # last 45 days; run by the weather-fade workflow after each paper trade
python lab/export_overview.py               # variant leaderboards, including weather round 3
python lab/export_overview.py path/to/weather-fade/day-ahead/results/leaderboard.json
```

Checks: with default settings the browser reproduces the Python results (REMIT 2024 £24,021 vs £24,017; imbalance test
£19.65k vs £19.73k in Python on the same corrected data; the small gap is rounding in the exported JSON).

The test period is hidden until the viewer presses the lock in the header, and each tab counts how many settings were
tried and shows the Sharpe ratio luck alone would give the best of that many (expected maximum of N normal draws).
