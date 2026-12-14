# REMIT outage strategy (GB power, swarm)

When a GB power station trips, its owner must publish a REMIT message within about an hour. Less supply should lift prices
for the hours affected. This strategy buys power for those hours only when it expects the rise to beat what the market had
already priced in. **Paper trading only. Not financial advice.**

Dashboard: https://bruno-crosbie.github.io/Power-strategies/remit.html

## Data (all free, Elexon Insights API, no key)
| Data | Dataset | Why |
|---|---|---|
| REMIT outage messages since Jan 2021 (325,000; 53,000 unplanned outages) | `datasets/REMIT` | The signal; publish time = when the market learned the news |
| Half-hourly price | Market Index Data, APX provider | What a trade earns |
| System (imbalance) price | `balancing/settlement/system-prices` | Alternative exit tested by variant H |
| Wind, demand and margin forecasts, as issued | WINDFOR, NDF, OCNMFD | System tightness, using only forecasts published before 09:00 UTC on the day before delivery |

## How a trade is scored (`harness/evaluate.py`, shared by every variant)
- Entry at the first half-hour starting at least 15 minutes after the message is published.
- P&L per MWh = settled MID price − shared baseline "fair price before the news" (`harness/baseline.py`, LightGBM on
  day-ahead information, trained on 2021–2023 and frozen) − £2/MWh cost. Results are also shown with £3 and £5 slippage,
  because free data cannot show the exact price at the minute of the message.
- Max 50 MW open, £10,000 daily loss limit.

## Swarm
Nine variants were built by separate agents (`variants/A`…`I`, briefs in `variants/BRIEF*.md`), trained on 2021–2023 and
ranked once on 2024. Losers were cut.

| Variant | 2024 trades | 2024 P&L | With £3 slippage | Verdict |
|---|---|---|---|---|
| E. Tight-system filter | 65 | +£24,017 | +£4,705 | Kept |
| I. Robust outage-only ML | 124 | +£13,687 | +£2,175 | Kept |
| A. Rule of thumb | 0 | £0 | £0 | Cut |
| C. Lookup table | 0 | £0 | £0 | Cut |
| F. Big single units | 18 | −£25,897 | −£37,372 | Cut |
| D. Classifier | 75 | −£40,984 | −£46,901 | Cut |
| G. Early-return short | 116 | −£48,495 | −£101,145 | Cut |
| B. Boosted trees | 65 | −£97,164 | −£120,264 | Cut |
| H. System-price exit | 824 | −£102,428 | −£197,173 | Cut |

E (round 1) was then run once on the locked test, Jan 2025 – Nov 2026: 160 trades, +£6,266 before slippage, −£34,871
with £3. I came from round 2, after the test had been used, so live paper trading from 1 Dec 2026 is the clean test for both.

Lessons: models fed price history learned when the baseline was wrong, not anything about outages, and collapsed in 2024.
Any real outage edge is about £1–4/MWh, close to realistic intraday slippage.

## Files
- `src/` – Elexon pullers (`pull_remit.py`, `pull_prices.py`, `pull_forecasts.py`) and `build_base.py` (event table + half-hourly grid)
- `harness/` – day-ahead features, frozen baseline model, shared scorer
- `variants/` – the nine variants, each with `model.py` and its trades
- `export_results.py` – re-scores the swarm and writes `results/backtest.json` and trade tables
- `live.py` – one paper-trading run: pull recent data, score E and I since 1 Dec 2026, rebuild `docs/remit.html`
- `report.py`, `page_template.html` – the dashboard
- `../.github/workflows/remit.yml` – runs `live.py` every 3 hours on GitHub Actions

Run locally: `pip install -r requirements.txt && python live.py` (data goes to `remit/data/`, or set `REMIT_DATA`).
The full history pull for the backtest is `python src/pull_remit.py 2021 2026`, `python src/pull_prices.py`, `python src/pull_forecasts.py`.
