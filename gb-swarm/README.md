# Ten-model test of the GB auction and imbalance trade

Ten models for the trade of `mega/`, each built separately on data to December 2024 and scored once on 2025 to 2026. Page: `docs/gb-swarm/`. Rules, with the additions made on the way and
when: `RULES.md`. Each model's own account: `entries/*/NOTES.md`. Logged runs: `trials/`.

| 10 MW, after costs and own impact, 2025 to 23 Dec 2026 | Net | Sharpe | t |
|---|---|---|---|
| Reference (`mega/`) | £166,503 | 2.26 | 3.09 |
| Planned final model: average of five selected models and the reference | £127,415 | 2.16 | 2.95 |
| `long_memory`, hourly revision at the market index | £192,667 | 2.82 | 3.67 |
| `long_memory_block`, four-hour revision at the harsher fill (paper traded) | £133,568 | 1.89 | 2.39 |

- **Marks for the planned final model:** 1 met, 2 failed (Sharpe and yearly gain below the reference), 3 failed (t below 3.2), 4 met (£91,829 in Oct 2020 to Jun 2021), 5 met. It was rejected.
- **`long_memory`** was one of the five fixed before the score and passed the single-model mark (t 2.8). Gain over the reference in the two later checks together: £30,787, t 1.77.
- **Fill.** The market index includes two-hour and four-hour trades, so hourly fills at it are too kind. With the auction price plus the block's mean move as the fill, the reference falls from £166,503 to
  £121,128. `long_memory_block` was written after the scores to trade what can be traded. It was not tuned.

| File | Content |
|---|---|
| `harness.py`, `combine.py` | test bench, later-data test, averaging and scores |
| `second.py` | October 2020 to June 2021, which no earlier study ran the revision on |
| `fills.py` | results by trade price |
| `live/` | daily paper trade, rules in `live/rules.md`, job `gb-swarm.yml` |
| `inputs/table_old.parquet` | hourly inputs 2016 to 2020 for training (Elexon, NESO, Open Power System Data) |
