# Power desk search

Strategies for several power markets, each fixed on older data and scored once on prices kept locked until the end.
Page: `docs/power-desk/`. Result: New York zone spreads passed and held up in the audit at small size. GB, California, New England and outright New York
trades made money but missed the pass mark. MISO passed as scored and was rejected by the audit.

| File | Contents |
|---|---|
| `RULES.md` | Data split, pass marks and combined book rule, committed before the results they apply to |
| `BRIEF.md` | Instructions given to each analyst |
| `common/desk.py` | Guarded downloads and the shared scorer |
| `newyork/`, `gb/`, `newengland/`, `miso/`, `caiso_crr/` | `strategy.py` (frozen), `NOTES.md` (rule, reason, timing, costs) and `trials.csv` (versions compared) |
| `nextday/` | Broker price study, no strategy handed in |
| `transfer/` | New York rule run unchanged in Texas and New England |
| `AUDIT.md` | Checks on the two strategies that passed as scored |
| `results/` | Daily or monthly profit of each strategy, and the New York orders. No market prices are stored |
| `build.py` | Writes the page data |
