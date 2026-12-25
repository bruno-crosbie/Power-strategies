# Five GB power ideas

Five original ideas, each tested once on data it had never seen. None passed.

The rules, versions and pass mark were committed before any scoring ([RULES.md](RULES.md)). Versions were chosen on
21 Sep 2021 to 31 Dec 2024 and scored on 1 Jan 2025 to 23 Dec 2026, 10 MW flat, after costs of £3/MWh (day-ahead to
MID) or £1/MWh (MID to imbalance price). A pass needed a t-statistic of 2.8.

| Idea | Versions | Design profit (t) | Unseen profit (t) | Verdict |
|---|---|---|---|---|
| Subsidy cliff | 4 | £6.2k (1.2) | -£0.6k (-0.2) | Reject |
| One-way valve | 4 | -£9.7k (-0.4) | -£7.7k (-1.2) | Reject |
| Cold fleet | 6 | -£137.4k (-2.3) | £2.5k (0.1) | Reject |
| Grid clock | 6 | £151.3k (2.2) | -£60.1k (-1.2) | Reject |
| Once bitten | 6 | -£103.5k (-2.8) | £0.2k (0.0) | Reject |
| Cold fleet, reversed (follow-up) | 6 | £218.5k (2.9) | £9.6k (0.2) | Reject |

The reversed cold fleet is the one real finding. When the next day's peak needed more non-wind supply than had run in
the previous 48 hours, the day-ahead price for 16:00 to 20:00 was above the later traded price in every design year. The
average gap was £18.6/MWh before costs in 2021 to 2024, mostly from 2021 and 2022, and £4.4/MWh in 2025 and 2026, too
little to trade.

Limits: MID is an average of trades, not a guaranteed fill. The cold fleet forecasts end on 16 December 2026 and some
days have none. The unseen period is now used for these rules.

Run: `python pull.py CACHE prices freq fuel reserve`, then `python ideas.py CACHE FORECASTS design` and `... unseen`.
FORECASTS holds Elexon NDF and WINDFOR histories with publish times.
