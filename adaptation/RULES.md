# Rules, fixed before any result was seen (25 December 2026)

## Purpose
A study of how a GB power strategy earns, goes stale, is updated and is stopped, and of whether a model with far more
parameters than data points can be useful. It is not a claim of a new tradable strategy.

## Data and trade
- `rolling/build_dataset.py` dataset: 13 inputs known 90 minutes before each half-hour, Jul 2021 to 13 Dec 2026.
- Trade: imbalance price minus market index price (SIP - MID), up to 50 MW, cost £1/MWh.
  Trade only when the forecast is at least £5/MWh; full size at £20/MWh. Same rule for every model.
- Training targets are clipped to +/-£100/MWh and inputs to +/-3 standard deviations. P&L is never clipped.
- One full day is left out between training and trading.
- Periods: early = Jan 2022 to Dec 2023; later = Jan 2024 to 13 Dec 2026. The later period was already used by the
  Rolling ML study, so it is NOT unseen. A finding counts only if it holds in both periods.
- MID is an index of trades, not a price that is guaranteed to be available, so all P&L is an upper estimate.

## Test 1. Where the money comes from
Simple rules and the ridge model by year; share of P&L from the best 1% of half-hours; split by system long/short.

## Test 2. How often to update
- Ageing: a ridge trained on 365 days is frozen and scored at ages 0-30, 30-60 ... 690-720 days, compared with a model
  refitted monthly on the same days.
- Grid: window 30, 90, 180, 365, 730 days, all history; refit every 1, 7, 30, 90, 180, 365 days, never.

## Test 3. Loss rules
Applied to every strategy in the Test 2 grid, one day of delay. Trigger X = 2 x (trailing 180-day daily s.d.) x sqrt(30).
1. none; 2. stop 30 days after a drawdown of X; 3. stop until 30-day paper P&L is positive; 4. half size at X, quarter at 2X;
5. constant-risk sizing (trailing 30-day s.d., multiple capped at 2); 6. trade only if 90-day paper P&L is positive;
7. stop for good at 2X.
Placebo: the same on/off pattern moved to random dates (circular shift, 200 draws). A rule has timing value only if it
beats the placebo average in both periods.
Also: how likely a losing spell is for a strategy that still works, and how long a dead strategy takes to detect.

## Test 4. Massive over-parameterisation
- Model: one hidden layer of P random ReLU neurons, output weights fitted by least squares. P from 10 to 1,000,000, plus
  the exact infinite-P limit (arc-cosine kernel). Training rows T = 30 days (1,440) and 90 days (4,320); 365 days for the limit.
- "No penalty" is the minimum-norm solution: it passes through every training point once P > T. Penalties 1e-4 to 1 also run.
- Refit every 30 days. Both targets and features are centred in the training window.
- Primary score: out-of-sample R2 against a zero forecast (target clipped at +/-£100). Secondary: P&L under the common rule.
- "Overfitting became a benefit" requires the largest unpenalised model to beat ALL of: the best small model (P < T/4),
  the 13-input ridge, and the same huge model with a penalty, with a paired daily t above 2 in both periods.
- "Recovery" (a weaker claim) requires only that it beats the model at P = T.
- Placebo: training targets shuffled by day.
Every number is reported, including those that fail.

## Added after the first results (labelled as such wherever they are reported)
- Test 3: "refit only when it hurts", a frozen 365-day model refitted when the drawdown trigger is hit.
- Test 4: the price-level comparison (`overfit.py ... price`). Same models and split, but the target is MID itself.
  Reason: the first results were poor for a target that is almost all noise, and the theory says noise is what decides it.
- Test 4: correlation between forecast and outcome, because a forecast of the wrong size can still have the right direction.
- Changes of scope for run time: the 90-day window stops at 100,000 neurons plus the infinite limit; the 365-day window
  runs only the infinite limit with penalties 0, 0.001 and 0.1, refitted every 90 days (the ridge it is compared with too).

# Test 5. Ways of adapting (fixed 26 December 2026, before its results were seen)
Baseline: 13-input ridge, last 365 days, refitted weekly. Same trade, costs, periods and one-day gap as above.
Every setting below is fixed in advance; nothing is tuned. One change at a time.

| Family | Method | Setting |
|---|---|---|
| Memory | all history | expanding window |
| Memory | fade old data | half-life 90 days, all history |
| Memory | average short and long windows | 56, 84, 112, 714, 721, 728 days (Marcjasz et al. 2018) |
| Memory | similar days | 180 past days nearest in wind, demand, price level and system length |
| Model | drifting weights | Kalman filter, daily, started from the baseline of the first day; weight drift s.d. of £0.1/MWh a day per input |
| Model | correct recent bias | actual regressed on forecast over 28 days, half-way shrunk to no correction |
| Model | alarm then forget | memory cut to 60 days when 20-day error is 2 s.d. above its one-year mean, then regrows |
| Vote | weight by recent accuracy | 6 windows (30 to all), exponential weights on 60-day error |
| Vote | follow the leader | the window with the lowest 60-day error |
| Trade | scale to current price swings | target divided by trailing 30-day s.d., multiplied back |
| Trade | constant risk | size by trailing 180-day over 30-day P&L s.d., at most 2 |
| Trade | moving entry threshold | £2, 5, 8 or 12, best 180-day profit, chosen monthly |
| Combined | one from each family | window average, recent-bias correction, scaled target, constant risk |

Pass, forecast methods: lower squared error than the baseline with a paired daily t above 2 in both periods.
Pass, trade methods (scaled, risk, threshold, combined): higher Sharpe ratio in both periods, and a paired t above 2 on
risk-equalised daily P&L over the whole span. All are reported.

Added after the first results of Test 5: the forecast methods were repeated on the market price itself, because the published
gains come from prices and demand, not from price gaps. Same settings; Kalman drift scaled to the size of the target.
