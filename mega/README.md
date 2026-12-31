# Combined GB power strategy

One strategy built from the earlier GB work: limit orders in the day-ahead auction, a revision 8.5 hours before each hour, settlement at the system
price, one 10 MW limit. Page: `docs/mega/`. Rules fixed before any result: `RULES.md`.

| 10 MW, after costs and own price impact | Net | Sharpe | t |
|---|---|---|---|
| Oct 2022 to Dec 2024, settings chosen here | £353,356 | 3.37 | 4.7 |
| 2025 to 23 Dec 2026, scored once, prices used by earlier studies | £166,503 | 2.26 | 3.1 |
| Oct 2017 to Sep 2020, scored once, revision never run there before | £272,621 | 6.07 | 8.8 |

- Three of four marks met. Not met: a higher Sharpe ratio than the present five-model book (2.14 against 2.20).
- In 2025 and 2026 the revision added nothing over the auction alone (-£4,613). In 2017 to 2020 it added £98,400 (t 3.7).
- Weather engine, supply stack, outage notices and scaling by recent skill were tried and not kept.
- A within-day fill £3/MWh worse removes the 2025 to 2026 profit. If every position had to be closed before settlement, £107,543 would remain.

| File | Content |
|---|---|
| `fetch.py`, `old_inputs.py`, `table.py` | downloads and one hourly table of what was known at each decision |
| `auction.py`, `desk.py` | auction rule and scorer, copied from the power desk search |
| `model.py` | forecasts, position rule, profit with own impact (`impact.csv`) |
| `study.py`, `final.py` | choices, then the scores |
| `checks.py`, `round2.py` | attempts to break it; second version trained on all years since 2016 |
| `test_leak.py` | scrambles later data and checks that decisions do not change |
| `export.py` | data for the page |
| `live/` | daily paper trade: rules, orders, rebuilt revisions and ledger, run by `.github/workflows/mega.yml` |

`MEGA_DATA` holds the inputs. The older years also need `opsd/gb.parquet` and `ext/*.parquet`, and the optional inputs need `weather/`, `stack.parquet` and
`remit.parquet` (see `table.py`).

```
python fetch.py new && python fetch.py old && python fetch.py final && python old_inputs.py
python table.py new && python table.py old && python test_leak.py
python study.py choose && python study.py score && python study.py older
python checks.py && python round2.py && python export.py
```

`python live/live.py --check` compares the daily job with the backtest on six past days: positions agree within rounding.
