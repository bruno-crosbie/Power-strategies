# Solar input to the imbalance model

The current live paper model is unchanged. The solar version is paper traded next to it from 25 December 2026.

## Summary
Three solar inputs were added to the retained model (`linear_niv`): NESO's latest solar forecast, its revision since the day
before, and the recent error against Sheffield Solar's output estimate. On January to November 2026, paper profit
rose from £19.7k to £77.9k. The gain held in 10 of 11 months.

## Method
- The original walk-forward, costs and position limits are unchanged. SIP equal to MID is treated as a zero gap.
- Five versions were compared on July to December 2025. One was chosen and run once on 2026. The rule set beforehand was a
  profit after £3/MWh extra slippage and a daily gain with t of at least 2.
- The 2026 period had already been used once for the original model. It had not been used for any solar input.

## Findings
| | 2025 validation, unchanged | 2025 validation, with solar | 2026, unchanged | 2026, with solar |
|---|---|---|---|---|
| Net P&L | £5.1k | £15.0k | £19.7k | £77.9k |
| After £3/MWh extra slippage | -£4.3k | -£7.7k | -£4.1k | £14.6k |
| Trades | 359 | 804 | 816 | 1,951 |
| Hit rate | 66% | 69% | 67% | 68% |
| Max drawdown | -£6.3k | -£8.4k | -£10.3k | -£16.9k |
| Daily gain, t | | 1.5 | | 2.6 |

**Why it may work.** On high-solar half-hours the system tends to be long, so the imbalance price settles below the within-day
price. The average gap was negative in 2024, 2025 and 2026 when forecast solar was above 7 GW.

**Checks** (`solar_checks.py`)
- With all solar data arriving an hour later, the 2026 gain was £50.2k (t = 2.4).
- Without the output estimate, which is revised later, the gain was £49.4k (t = 2.4). The result does not depend on revised data.
- With yesterday's solar forecast in place of today's, the gain was £31.4k. So about half comes from the season and time of day.

## Live comparison
`solar_live.py` runs straight after the current model's live step, with the same decision window, costs and limits. It writes to
`results/live_trades_solar.csv`, including the solar values it used. The page scores both models only on half-hours that both decided.
- If the solar forecast is missing, the half-hour is left blank.
- The live version uses Sheffield Solar's figures as first published, so it also tests the effect of later revisions.
- One other difference remains. The solar version treats SIP equal to MID as a zero gap, as in this study. The current live model
  trains on small rounding errors in those half-hours. Correcting that changed its 2026 backtest profit by about £0.2k.

## Limitations
- The validation gain was not distinguishable from zero (t = 1.5). The case rests mainly on 2026.
- Five days made £42.1k of the £77.9k.
- The model breaks even at a cost of about £4.70/MWh. MID is an average price, not a price that could certainly be traded.
- Sheffield Solar only serves its revised estimates. The live value on the day may differ.
- More trades and a deeper drawdown: risk rose along with profit.

## Files
`solar_input.py` downloads, versions and the 2026 run · `solar_checks.py` checks · `solar_live.py` live step · `results/solar_input_*.json`
