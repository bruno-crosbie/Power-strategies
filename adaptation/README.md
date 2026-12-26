# How GB power strategies adapt

Study of one GB trade (imbalance price against market index price, 2022 to 2026): where the income comes from, how fast a
model goes stale, which loss rules help, and whether a model with up to 1,000,000 parameters can be useful.
Page: `docs/strategy-adaptation/`. Rules, fixed before results: [RULES.md](RULES.md).

| File | Purpose |
|---|---|
| `update.py` | Income by year, ageing of a frozen model, window by refit grid |
| `ways.py` | Thirteen ways of adapting against one baseline; `ways.py price` repeats them on the market price |
| `losses.py` | Loss rules against random-date versions, normal losing spells, time to detect a dead edge |
| `overfit.py` | Random-neuron models from 10 to 1,000,000 parameters and the infinite limit |
| `limit365.py` | Infinite limit with one year of training data |
| `score_overfit.py`, `build.py` | Scores and page data |

Rebuild (from the repository root): `python rolling/build_dataset.py <data dir>`, `python adaptation/update.py`,
`python adaptation/losses.py`, `python adaptation/overfit.py 30 1000000 0`, `overfit.py 30 30000 1`, `overfit.py 30 30000 2`,
`overfit.py 90 100000 0`, `overfit.py 30 30000 0 price`, `python adaptation/limit365.py`, then `score_overfit.py` and `build.py`.
The large runs take about two hours on four cores and must run one at a time.
