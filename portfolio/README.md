# Portfolio: the five live models as one book

Page: https://bruno-crosbie.github.io/Power-strategies/lab/#portfolio (all search and walk-forward maths runs in the browser).

## Models and standard size (weight 1×)
| Model | Strategy | Standard size | Own cost |
|---|---|---|---|
| imbalance | Imbalance, linear NIV | up to 50 MW per half-hour | £1/MWh |
| remit_E | REMIT, E tight-system rule | 25 MW per outage | £2/MWh |
| remit_I | REMIT, I outage-only ML | 25 MW per outage | £2/MWh |
| ridge_spread3 | Weather fade, ridge spread | 10 MW per hour | £3/MWh |
| ridge_limit3 | Weather fade, ridge limit orders | 10 MW per hour | £3/MWh |

## Method
- Daily P&L of each model from its own backtest (`export_history.py`), Jan 2024 to Nov 2026. All five overlap from Jul 2025.
- Weight search (`optimise.py`): every combination of 0 to 3× in steps of 0.5× (16,807). Objective: highest P&L in the
  fit window with maximum drawdown no deeper than £25k. A Sharpe objective alone is scale-free, so a risk limit is
  needed to set the size of the book.
- Fit window Jul 2025 to Jun 2026; check window Jul to Nov 2026; walk-forward with 3, 6 and 12-month lookbacks.
- Live weights: the same search on the whole Jul 2025 to Nov 2026 history. They were chosen after the check, so the
  live paper book (from 15 Dec 2026) is their only independent test.

## Findings
| | Fit Jul 2025 – Jun 2026 | Check Jul – Nov 2026 |
|---|---|---|
| Best single model at 1× (imbalance) | £26.6k, Sharpe 2.14 | −£1.8k |
| All five at 1× | £96.4k, Sharpe 2.70, DD −£16.3k | −£32.8k, DD −£68.1k |
| Fit-window optimum (3 / 1 / 3 / 2.5 / 1) | £211.3k, Sharpe 2.96, DD −£23.9k | −£45.1k, DD −£107.1k |

- Correlation of daily P&L between strategies is low (−0.20 to 0.18 in the fit window), so combining raises the Sharpe ratio.
- The weather pair is correlated at 0.83 and behaves as one position.
- REMIT E and I lost £63k together at 1× in Nov 2026 (mostly 16–20 Nov). The fit-window optimum held 4× of REMIT in
  total, so the check-window loss came almost entirely from there.
- Walk-forward Jul 2025 – Nov 2026: 3-month lookback −£5.4k (Sharpe −0.03), 6-month £9.2k (0.06), 12-month £134.1k
  (1.01). Short lookbacks chase recent months, and a drawdown measured on a short window understates tail risk.
- Live weights: imbalance 3×, REMIT E 0×, REMIT I 1×, weather spread 3×, weather limit 0.5×
  (in-sample over Jul 2025 – Nov 2026: £177.0k, Sharpe 2.20, DD −£22.3k).

## Data notes
- Imbalance P&L uses `imbalance/harness.py` re-run with SIP − MID rounded to 4 dp, so SIP == MID half-hours score zero
  (stored in `results/inputs/`). The committed imbalance results still carry the float-noise labels.
- REMIT I had not been run on Jan 2025 – Nov 2026. `remit_I_test.py` runs it once (best case entry): −£0.4k.
- Weather fade P&L is re-run from `weather-fade/day-ahead` (train and validation match `leaderboard3.json` exactly).

## Files
| File | What it does |
|---|---|
| `export_history.py` | builds `results/daily_history.csv` from each strategy's backtest |
| `remit_I_test.py` | one run of REMIT I on Jan 2025 – Nov 2026 |
| `optimise.py` | weight search, check window, walk-forward; writes `results/weights.json` |
| `live.py` | combines the live ledgers at the live weights; writes `results/live_daily.csv` and `docs/lab/data/portfolio.json` |
| `.github/workflows/portfolio.yml` | runs `live.py` every 3 hours |
